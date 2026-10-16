from __future__ import annotations

import itertools
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="command-deck")
_lock = threading.Lock()
_seq = itertools.count(1)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


@dataclass
class Job:
    id: str
    command: str
    status: str = "queued"
    output: str = ""
    submitted_at: str = field(default_factory=_now)
    finished_at: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "id": self.id,
            "command": self.command,
            "status": self.status,
            "output": self.output,
            "submitted_at": self.submitted_at,
            "finished_at": self.finished_at,
        }


_jobs: dict[str, Job] = {}


def reset_jobs() -> None:
    global _seq
    with _lock:
        _jobs.clear()
        _seq = itertools.count(1)


def get_job(job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(job_id)


def submit_job(command: str, fn) -> Job:
    job_id = f"job-{next(_seq)}"
    job = Job(id=job_id, command=command, status="queued")
    with _lock:
        _jobs[job_id] = job

    def run() -> None:
        job.status = "running"
        try:
            job.output = fn()
            job.status = "done"
        except Exception as exc:
            job.output = str(exc)
            job.status = "error"
        job.finished_at = _now()

    _executor.submit(run)
    return job
