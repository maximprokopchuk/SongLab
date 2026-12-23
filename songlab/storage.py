"""Local project storage. No accounts, telemetry, or cloud storage."""
import json
import os
import re
import threading
import uuid
from pathlib import Path

def default_root():
    import sys
    if sys.platform == 'win32':return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'SongLab'
    if sys.platform == 'darwin':return Path.home()/'Library/Application Support/SongLab'
    return Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'SongLab'

ROOT = Path(os.environ.get("SONGLAB_DATA", str(default_root())))
PROJECTS = ROOT / "projects"
MODELS = ROOT / "models"
LOCK = threading.RLock()


def initialize():
    for path in (ROOT, PROJECTS, MODELS):
        path.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TORCH_HOME", os.environ.get("SONGLAB_MODELS", str(MODELS)))
    os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / "cache/numba"))
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "cache/matplotlib"))
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "4")


def project_dir(project_id):
    if not re.fullmatch(r"[a-f0-9]{32}", project_id):
        raise ValueError("Неверный идентификатор проекта")
    path = PROJECTS / project_id
    if not path.is_dir():
        raise FileNotFoundError("Проект не найден")
    return path


def create(title):
    project_id = uuid.uuid4().hex
    (PROJECTS / project_id).mkdir(parents=True)
    import time
    data = {"id": project_id, "title": title[:200], "created": time.time(),
            "duration": 0, "stems": [], "analysis": {}, "transcriptions": {},
            "settings": {"semitones": 0, "tempo": 1.0, "gains": {}, "muted": [],
                         "loop_a": 0, "loop_b": 0, "loop": False,"count_in":1}}
    save(data)
    return data


def load(project_id):
    with LOCK:
        return json.loads((project_dir(project_id) / "project.json").read_text(encoding='utf-8'))


def save(data):
    with LOCK:
        path = project_dir(data["id"]) / "project.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2),encoding='utf-8')
        temporary.replace(path)


def update(project_id, **changes):
    with LOCK:
        data = load(project_id)
        data.update(changes)
        save(data)
        return data


def all_projects():
    result = []
    for path in PROJECTS.glob("*/project.json"):
        try:
            result.append(json.loads(path.read_text(encoding='utf-8')))
        except (ValueError, OSError):
            pass
    return sorted(result, key=lambda x: x["created"], reverse=True)


def asset(project_id, name):
    root = project_dir(project_id).resolve()
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise FileNotFoundError("Файл не найден")
    return path


initialize()
