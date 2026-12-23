"""Exercise the bundled model worker without opening/installing the Mac application."""
import argparse
import json
import os
import queue
import subprocess
import threading
import uuid
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("app", type=Path)
parser.add_argument("--data-dir", type=Path, required=True)
args = parser.parse_args()
is_mac=args.app.suffix==".app"
resources = args.app.resolve() / "Contents/Resources" if is_mac else args.app.resolve()
runtime=resources/"python" if is_mac else resources/"runtime"
executable=runtime/"bin/python3.11" if is_mac else runtime/"python.exe"
args.data_dir.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
env.update(PYTHONHOME=str(runtime), PYTHONPATH=str(resources / "engine"),
           PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1", SONGLAB_DATA=str(args.data_dir.resolve()),
           SONGLAB_MODELS=str(resources / "models"))
events = queue.Queue()
log = (args.data_dir / "verification.log").open("w")
process = subprocess.Popen([str(executable), "-u", "-m", "songlab"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,cwd=str(resources/"engine"), text=True, encoding="utf-8", env=env,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)


def reader():
    for line in process.stdout:
        try:
            events.put(json.loads(line))
        except ValueError:
            events.put({"event": "error", "error": "Non-JSON output: " + line[:200]})
    events.put({"event":"error","error":"Worker exited before completing the request"})


threading.Thread(target=reader, daemon=True).start()


def request(command, payload=None):
    request_id = uuid.uuid4().hex
    process.stdin.write(json.dumps({"id": request_id, "command": command, "payload": payload or {}}) + "\n")
    process.stdin.flush()
    while True:
        event = events.get(timeout=300)
        if event.get("event") == "progress": print(event.get("message"),flush=True)
        if event.get("event") == "error":
            raise RuntimeError(event.get("error"))
        if event.get("id") == request_id and event.get("event") == "result":
            return event["result"]


try:
    ready = events.get(timeout=60)
    assert ready["event"] == "ready", ready
    assert "url" not in ready and "port" not in ready
    project = request("demo")
    assert len(project["stems"]) == 6
    print("Bundled Demucs: 6 stems", flush=True)
    pid = project["id"]
    fixture=args.data_dir/'fixture.musicxml'
    fixture.write_text('<score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Гитара</part-name><midi-instrument id="I1"><midi-program>31</midi-program></midi-instrument></score-part></part-list><part id="P1"><measure number="1"><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes><direction><sound tempo="120"/></direction><note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration><type>whole</type><notations><technical><string>1</string><fret>0</fret><other-technical>palm mute</other-technical></technical></notations></note></measure></part></score-partwise>')
    document=request('import_score',{'project_id':pid,'path':str(fixture.resolve())})
    assert len(document['parts'])==1 and document['parts'][0]['notes'][0]['pitch']==64
    assert document['parts'][0]['notes'][0]['techniques']==['palm-mute']
    document=request('sync_score',{'project_id':pid,'anchors':[{'score':0,'audio':1},{'score':2,'audio':3.5}]})
    assert document['parts'][0]['notes'][0]['start']==1
    request('settings',{'project_id':pid,'changes':{'tempo':.8,'semitones':2,'count_in':2}})
    document=request('practice_document',{'project_id':pid})
    assert document['parts'][0]['notes'][0]['pitch']==66
    (args.data_dir/'practice-preview.json').write_text(json.dumps(document))
    engraved=request('score_document',{'project_id':pid,'stem':'all'})
    assert all(Path(p['path']).read_bytes().startswith(b'\x89PNG') for p in engraved['engraving']['pages'])
    for fmt in ('musicxml','mid','json'):
        result=request('export_notation',{'project_id':pid,'stem':'all','format':fmt})
        assert Path(result['path']).stat().st_size>30
    result=request('export',{'project_id':pid,'format':'mp3','muted':['guitar'],'gains':{'bass':.8},'tempo':.8,'semitones':2})
    assert Path(result['path']).stat().st_size>1000
    print('Bundled MusicXML, authored technique, synchronization, transpose, PDF and audio/MIDI exports: verified',flush=True)
    process.stdin.write('{"command":"shutdown"}\n')
    process.stdin.flush()
    process.wait(timeout=20)
    assert process.returncode == 0
    print("Bundle verification passed without GUI or installation", flush=True)
finally:
    if process.poll() is None:
        process.kill()
    process.communicate()
    log.close()
