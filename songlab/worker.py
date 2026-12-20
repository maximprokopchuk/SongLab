"""Private IPC worker for the native macOS app. No HTTP, browser or API keys."""
import contextlib
import json
import shutil
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from . import __version__, audio, engraving, jobs, notation, storage

OUTPUT = sys.stdout
OUTPUT_LOCK = threading.Lock()
ACTIVE = {}
CANCELLED = set()
ASSETS = Path(__file__).parent / "assets"


def emit(value):
    with OUTPUT_LOCK:
        OUTPUT.write(json.dumps(value, ensure_ascii=False) + "\n")
        OUTPUT.flush()


class WorkerJob(jobs.Job):
    def __init__(self, request_id, kind, project_id=None):
        super().__init__(kind, project_id)
        self.request_id = request_id

    def report(self, progress, message):
        super().report(progress, message)
        emit({"id": self.request_id, "event": "progress", "progress": self.progress,
              "message": message, "project_id": self.project_id})


def public_project(item):
    summaries = {stem: dict(summary) for stem, summary in item["transcriptions"].items()}
    for stem, summary in summaries.items():
        if "full" not in summary:
            path = notation.transcription_path(item["id"], stem)
            if path.exists():
                data = json.loads(path.read_text())
                summary["full"] = data.get("start", 0) <= .05 and data.get("end", item["duration"]) >= item["duration"] - .05
    return {**item, "transcriptions": summaries, "directory": str(storage.project_dir(item["id"]))}


def settings(project_id, changes):
    allowed = {"title", "bpm", "key", "root", "mode", "gains", "muted", "loop_a", "loop_b", "loop"}
    if not set(changes) <= allowed:
        raise ValueError("Неизвестная настройка")
    if any(name not in audio.STEMS + ["original"] or not 0 <= gain <= 2
           for name, gain in changes.get("gains", {}).items()):
        raise ValueError("Громкость должна быть от 0 до 200%")
    if "bpm" in changes and not 20 <= float(changes["bpm"]) <= 400:
        raise ValueError("BPM должен быть от 20 до 400")
    with storage.LOCK:
        item = storage.load(project_id)
        for key, value in changes.items():
            if key == "title":
                item[key] = str(value)[:200]
            elif key in ("bpm", "key", "root", "mode"):
                item["analysis"][key] = value
            else:
                item["settings"][key] = value
        storage.save(item)
    return public_project(item)


def validate_youtube(value):
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or parsed.hostname not in (
        "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        raise ValueError("Нужна HTTPS-ссылка на YouTube")
    if parsed.username or parsed.password or parsed.port:
        raise ValueError("Некорректная ссылка")
    return value.strip()


def import_youtube(job, payload):
    import yt_dlp
    url = validate_youtube(payload["url"])
    item = storage.create("YouTube · новая песня")
    job.project_id = item["id"]
    directory = storage.project_dir(item["id"])
    job.report(2, "Получение доступной аудиодорожки YouTube…")

    def hook(info):
        job.check()
        total = info.get("total_bytes") or info.get("total_bytes_estimate") or 1
        job.report(min(9, 2 + info.get("downloaded_bytes", 0) / total * 7), "Скачивание аудио YouTube…")

    options = {"format": "bestaudio/best", "outtmpl": str(directory / "youtube.%(ext)s"),
               "noplaylist": True, "quiet": True, "no_warnings": True, "socket_timeout": 25,
               "retries": 1, "max_filesize": 500 * 1024 * 1024, "cachedir": False,
               "progress_hooks": [hook], "js_runtimes": {}, "remote_components": [],
               "match_filter": yt_dlp.utils.match_filter_func("duration <= 1800 & !is_live")}
    try:
        with yt_dlp.YoutubeDL(options) as client:
            info = client.extract_info(url, download=True)
            if not info or info.get("is_live"):
                raise ValueError("Трансляции и записи длиннее 30 минут не поддерживаются")
            path = Path(client.prepare_filename(info))
            storage.update(item["id"], title=str(info.get("title", "YouTube"))[:200], source_url=url)
    except jobs.Cancelled:
        raise
    except Exception as exc:
        raise ValueError("YouTube не отдал аудио. Используйте MP3/WAV-файл. " + str(exc)[-350:]) from exc
    return public_project(audio.import_audio(job, item["id"], path, payload.get("separate", True)))


def execute(job, command, payload):
    project_id = payload.get("project_id")
    if command == "projects":
        return [public_project(item) for item in storage.all_projects()]
    if command == "project":
        return public_project(storage.load(project_id))
    if command == "settings":
        return settings(project_id, payload["changes"])
    if command in ("import", "demo"):
        source = ASSETS / "demo.wav" if command == "demo" else Path(payload["path"])
        if not source.is_file() or source.stat().st_size > 500 * 1024 * 1024:
            raise ValueError("Выберите аудиофайл размером до 500 МБ")
        item = storage.create("First Light · демо SongLab" if command == "demo" else source.stem)
        job.project_id = item["id"]
        copied = storage.project_dir(item["id"]) / "input.audio"
        shutil.copyfile(source, copied)
        return public_project(audio.import_audio(job, item["id"], copied, payload.get("separate", True)))
    if command == "youtube":
        return import_youtube(job, payload)
    if command == "separate":
        return public_project(audio.separate(job, project_id))
    if command == "render":
        pitch, speed = int(payload["semitones"]), float(payload["tempo"])
        if not -12 <= pitch <= 12 or not .5 <= speed <= 1.5:
            raise ValueError("Высота: −12…+12 полутонов; скорость: 50…150%")
        return public_project(audio.render(job, project_id, pitch, round(speed, 2)))
    if command == "transcribe":
        if payload["stem"] not in audio.STEMS + ["original"]:
            raise ValueError("Неизвестная партия")
        return notation.transcribe(job, project_id, payload)
    if command == "transcribe_all":
        notation.transcribe_all(jobs.ProgressRange(job, 0, 85), project_id, payload)
        if payload.get("presentation") == "practice":
            return practice_document(project_id)
        return score_document(jobs.ProgressRange(job, 85, 100), project_id, payload.get("selected", "all"))
    if command == "practice_document":
        return practice_document(project_id)
    if command == "score_document":
        return score_document(job, project_id, payload.get("stem", "all"))
    if command == "notation":
        return notation.view(project_id, payload["stem"])
    if command == "edit_notes":
        for event in payload.get("changes", {}).get("notes", []):
            if not 0 <= event["pitch"] <= 127 or not 0 <= event["start"] < event["end"] <= 1800:
                raise ValueError("Проверьте высоту и длительность нот")
        return notation.edit(project_id, payload["stem"], payload["changes"])
    if command == "export":
        if payload["format"] not in ("wav", "mp3"):
            raise ValueError("Выберите WAV или MP3")
        result = audio.export_mix(job, project_id, payload.get("gains", {}), payload.get("muted", []),
                                  payload["format"], payload.get("start", 0), payload.get("end", 0))
        return {**result, "path": str(storage.asset(project_id, result["file"]))}
    if command == "export_notation":
        if payload["format"] not in ("mid", "musicxml", "txt", "json"):
            raise ValueError("Неизвестный формат")
        if payload["stem"] == "all" or payload["format"] in ("mid", "musicxml"):
            path = engraving.export(project_id, payload["stem"], payload["format"])
        else:
            path = notation.export(project_id, payload["stem"], payload["format"])
        return {"path": str(path), "name": path.name}
    if command == "delete":
        shutil.rmtree(storage.project_dir(project_id))
        return {"ok": True}
    raise ValueError("Неизвестная команда")


def score_document(job, project_id, stem):
    document = engraving.render(job, project_id, stem)
    score = notation.view(project_id, stem) if stem != "all" and notation.transcription_path(project_id, stem).exists() else None
    return {"engraving": document, "score": score, "project": public_project(storage.load(project_id))}


def practice_document(project_id):
    """Editable events for the native player; no page images or engraving work."""
    import hashlib
    project, parts = engraving.documents(project_id)
    signature = json.dumps([project["id"], project["duration"], project["analysis"], parts], sort_keys=True)
    return {"id": hashlib.sha256(signature.encode()).hexdigest()[:20],
            "project": public_project(project), "parts": parts}


def main():
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="songlab-worker")
    emit({"event": "ready", "version": __version__, "data_path": str(storage.ROOT)})

    def run(request):
        request_id = str(request["id"])
        payload = request.get("payload") or {}
        job = WorkerJob(request_id, request["command"], payload.get("project_id"))
        ACTIVE[request_id] = job
        try:
            if request_id in CANCELLED:
                job.cancelled.set()
            job.check()
            with contextlib.redirect_stdout(sys.stderr):
                result = execute(job, request["command"], payload)
            job.check()
            emit({"id": request_id, "event": "result", "result": result, "project_id": job.project_id})
        except jobs.Cancelled:
            emit({"id": request_id, "event": "cancelled"})
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            emit({"id": request_id, "event": "error", "error": str(exc)[:1200]})
        finally:
            ACTIVE.pop(request_id, None)
            CANCELLED.discard(request_id)

    for line in sys.stdin:
        try:
            request = json.loads(line)
            if request.get("command") == "cancel":
                target = str(request.get("payload", {}).get("id", ""))
                CANCELLED.add(target)
                if target in ACTIVE:
                    ACTIVE[target].cancelled.set()
                continue
            if request.get("command") == "shutdown":
                break
            if not isinstance(request.get("id"), str) or not isinstance(request.get("command"), str):
                raise ValueError("Неверный запрос")
            executor.submit(run, request)
        except Exception as exc:
            emit({"event": "error", "error": str(exc)})
    for job in list(ACTIVE.values()):
        job.cancelled.set()
    executor.shutdown(wait=True, cancel_futures=True)
