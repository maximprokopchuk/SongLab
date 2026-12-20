import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor


class Cancelled(Exception):
    pass


class ProgressRange:
    def __init__(self, parent, start, end):
        self.parent, self.start, self.end = parent, start, end
    def check(self):
        self.parent.check()
    def report(self, progress, message):
        self.parent.report(self.start + (self.end - self.start) * progress / 100, message)


class Job:
    def __init__(self, kind, project_id=None):
        self.id = uuid.uuid4().hex
        self.kind = kind
        self.project_id = project_id
        self.state = "queued"
        self.progress = 0
        self.message = "В очереди"
        self.error = None
        self.result = None
        self.cancelled = threading.Event()
        self.created = time.time()

    def report(self, progress, message):
        self.check()
        self.progress = max(0, min(99, float(progress)))
        self.message = message

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled()

    def public(self):
        return {key: getattr(self, key) for key in (
            "id", "kind", "project_id", "state", "progress", "message", "error", "result")}


EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="songlab-audio")
JOBS = {}


def submit(kind, function, project_id=None):
    job = Job(kind, project_id)
    # Keep a bounded history; completed results remain persisted in their projects.
    for key in list(JOBS):
        if len(JOBS) > 80 and JOBS[key].state in ("done", "error", "cancelled"):
            del JOBS[key]
    JOBS[job.id] = job

    def run():
        try:
            job.check()
            job.state = "running"
            job.result = function(job)
            job.check()
            job.state, job.progress, job.message = "done", 100, "Готово"
        except Cancelled:
            job.state, job.message = "cancelled", "Отменено"
        except Exception as exc:
            traceback.print_exc()
            job.state, job.error = "error", str(exc)[:1200]
            job.message = "Не удалось завершить обработку"

    EXECUTOR.submit(run)
    return job.public()
