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
resources = args.app.resolve() / "Contents/Resources"
args.data_dir.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
env.update(PYTHONHOME=str(resources / "python"), PYTHONPATH=str(resources / "engine"),
           PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", SONGLAB_DATA=str(args.data_dir.resolve()),
           SONGLAB_MODELS=str(resources / "models"))
events = queue.Queue()
log = (args.data_dir / "verification.log").open("w")
process = subprocess.Popen([str(resources / "python/bin/python3.11"), "-u", "-m", "songlab"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, env=env)


def reader():
    for line in process.stdout:
        try:
            events.put(json.loads(line))
        except ValueError:
            events.put({"event": "error", "error": "Non-JSON output: " + line[:200]})


threading.Thread(target=reader, daemon=True).start()


def request(command, payload=None):
    request_id = uuid.uuid4().hex
    process.stdin.write(json.dumps({"id": request_id, "command": command, "payload": payload or {}}) + "\n")
    process.stdin.flush()
    while True:
        event = events.get(timeout=300)
        if event.get("event") == "error":
            raise RuntimeError(event.get("error"))
        if event.get("id") == request_id and event.get("event") == "result":
            return event["result"]


try:
    ready = events.get(timeout=30)
    assert ready["event"] == "ready", ready
    assert "url" not in ready and "port" not in ready
    project = request("demo")
    assert len(project["stems"]) == 6
    print("Bundled Demucs: 6 stems", flush=True)
    pid = project["id"]
    document = request("transcribe_all", {"project_id": pid})
    assert len(document["project"]["transcriptions"]) == 6
    assert len(document["engraving"]["parts"]) == 6
    assert all(part["ready"] and part["full"] for part in document["engraving"]["parts"])
    assert document["engraving"]["pages"][-1]["last_bar"] == document["engraving"]["bars"]
    assert all(Path(page["path"]).read_bytes().startswith(b"\x89PNG") for page in document["engraving"]["pages"])
    print("Bundled full-song batch, 6-part engraving and PNG pages: verified", flush=True)
    practice = request("practice_document", {"project_id":pid})
    assert len(practice["parts"]) == 6 and all(p["ready"] for p in practice["parts"])
    assert "pages" not in practice and any(p["notes"] for p in practice["parts"])
    print("Bundled native player event document: verified", flush=True)
    score = request("transcribe", {"project_id": pid, "stem": "guitar", "end": 4})
    assert score["notes"], score
    assert score["model"].startswith("Dettato")
    print("Bundled Dettato:", len(score["notes"]), "notes", flush=True)
    project = request("render", {"project_id": pid, "semitones": 2, "tempo": 0.8})
    assert len(project["render"]) == 6 and project["settings"]["tempo"] == 0.8
    transposed = request("notation", {"project_id": pid, "stem": "guitar"})
    assert transposed["notes"][0]["pitch"] == score["notes"][0]["pitch"] + 2
    transposed["notes"][0]["pitch"] += 1
    transposed["notes"][0]["locked"] = False
    edited = request("edit_notes", {"project_id": pid, "stem": "guitar", "changes": {"notes": transposed["notes"]}})
    assert edited["notes"][0]["pitch"] == transposed["notes"][0]["pitch"]
    print("Pitch, tempo and transposed note editing: verified", flush=True)
    result = request("export", {"project_id": pid, "format": "mp3", "muted": ["guitar"], "gains": {"bass": 0.8}})
    assert Path(result["path"]).stat().st_size > 1000
    result = request("export_notation", {"project_id": pid, "stem": "guitar", "format": "musicxml"})
    assert Path(result["path"]).stat().st_size > 100
    for fmt in ("mid", "musicxml"):
        result = request("export_notation", {"project_id": pid, "stem": "all", "format": fmt})
        assert Path(result["path"]).stat().st_size > 100
    native_document = request("transcribe_all", {"project_id":pid,"presentation":"practice"})
    assert len(native_document["parts"]) == 6 and all(p["ready"] and p["full"] and p["model"].startswith("Dettato") for p in native_document["parts"])
    (args.data_dir / "practice-preview.json").write_text(json.dumps(native_document))
    print("Bundled MP3 and MusicXML exports: verified", flush=True)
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
