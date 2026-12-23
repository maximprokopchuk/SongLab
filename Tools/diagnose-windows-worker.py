"""Bounded diagnostics against an installed-layout runtime, no GUI/audio device."""
import json,os,queue,subprocess,sys,threading,time
from pathlib import Path
root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
env=os.environ.copy();env.update(OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='4',OMP_NUM_THREADS='4',PYTHONHOME=str(root/'runtime'),PYTHONPATH=str(root/'engine'),PYTHONUTF8='1',SONGLAB_DATA=str(out/'data'),SONGLAB_MODELS=str(root/'models'),PYTHONDONTWRITEBYTECODE='1')
script='import threading; threading.stack_size(16 * 1024 * 1024); import faulthandler; faulthandler.enable(); faulthandler.dump_traceback_later(20,repeat=True); import scipy.linalg, scipy.signal, torch; from songlab.worker import main; main()'
with (out/'worker-stacks.log').open('w',encoding='utf-8') as log:
    p=subprocess.Popen([str(root/'runtime/python.exe'),'-u','-c',script],cwd=root/'engine',env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW)
    q=queue.Queue()
    def read():
        for line in p.stdout:q.put(line)
        q.put('EOF')
    threading.Thread(target=read,daemon=True).start()
    def get(seconds=120):
        try:value=q.get(timeout=seconds);print(value[:1500],flush=True);return value
        except queue.Empty:print('TIMEOUT; process exit='+str(p.poll()),flush=True);return None
    try:
        get()
        for i,(command,payload) in enumerate([('projects',{}),('demo',{'separate':True})]):
            value=dict(id=str(i),command=command,payload=payload)
            print('SEND '+json.dumps(value),flush=True);p.stdin.write(json.dumps(value)+'\n');p.stdin.flush()
            start=time.monotonic()
            while time.monotonic()-start<240:
                event=get()
                if event is None or event=='EOF':break
                data=json.loads(event)
                if data.get('event') in ('result','error'):break
        if p.poll() is None:p.stdin.write('{"command":"shutdown"}\n');p.stdin.flush()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill()
    finally:
        if p.poll() is None:p.kill()
        p.communicate()
print((out/'worker-stacks.log').read_text(encoding='utf-8')[-12000:],flush=True)
