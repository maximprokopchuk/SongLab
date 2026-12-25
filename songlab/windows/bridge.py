"""Private JSON-lines worker, isolated from the Qt event loop and audio thread."""
import json
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from PySide6.QtCore import QObject,Signal
from .. import storage


class Bridge(QObject):
    ready=Signal();progress=Signal(float,str);failed=Signal(str)
    packet=Signal(object)
    def __init__(self,parent=None):
        super().__init__(parent);self.pending={};self.process=None;self.closing=False
        self.packet.connect(self.receive)
    def start(self):
        folder=storage.ROOT/'logs';folder.mkdir(parents=True,exist_ok=True)
        self.log=(folder/'songlab-windows.log').open('a',encoding='utf-8')
        exe=Path(sys.executable)
        if exe.name.lower()=='pythonw.exe':exe=exe.with_name('python.exe')
        env=os.environ.copy();env['PYTHONUTF8']='1';env['PYTHONDONTWRITEBYTECODE']='1'
        self.process=subprocess.Popen([str(exe),'-u','-m','songlab'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=self.log,text=True,encoding='utf-8',env=env,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        def read():
            try:
                for line in self.process.stdout:
                    if self.closing:break
                    self.packet.emit(json.loads(line))
            except Exception as exc:
                if not self.closing:self.failed.emit(str(exc))
            if not self.closing:self.failed.emit('Локальный обработчик завершился. Откройте SongLab заново; лог находится в папке проектов.')
        self.thread=threading.Thread(target=read,daemon=True);self.thread.start()
    def send(self,value):
        if not self.process or self.process.poll() is not None:raise RuntimeError('Локальная обработка ещё не готова')
        self.process.stdin.write(json.dumps(value,ensure_ascii=False)+'\n');self.process.stdin.flush()
    def request(self,command,payload,callback):
        key=uuid.uuid4().hex;self.pending[key]=callback
        try:self.send(dict(id=key,command=command,payload=payload))
        except Exception as exc:self.pending.pop(key,None);callback(None,str(exc))
        return key
    def receive(self,event):
        if event.get('event')=='ready':self.ready.emit();return
        if event.get('event')=='progress':self.progress.emit(event['progress'],event['message']);return
        callback=self.pending.pop(event.get('id'),None)
        if callback:callback(event.get('result'),None if event.get('event')=='result' else event.get('error','Обработка отменена'))
    def cancel(self,key):self.send(dict(command='cancel',payload=dict(id=key)))
    def stop(self):
        self.closing=True;process=self.process;self.process=None
        log=getattr(self,'log',None)
        if process:
            def finish():
                try:
                    process.stdin.write(json.dumps(dict(command='shutdown'))+'\n');process.stdin.flush();process.wait(timeout=2)
                except Exception:
                    process.terminate()
                    try:process.wait(timeout=2)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
                finally:
                    if log:log.close()
            threading.Thread(target=finish,name='SongLab worker shutdown',daemon=False).start()
        elif log:log.close()
