"""Р-3: озвучення довгих текстів у фоні з прогресом і скасуванням."""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import audio
from .engines import EngineError
from .models import VoiceSettings
from .service import Cancelled, LimitExceeded, Service


@dataclass
class Job:
    id: str
    user: str
    engine: str
    settings: VoiceSettings
    status: str = "queued"  # queued | running | done | failed | cancelled
    done: int = 0
    total: int = 0
    warnings: list[str] = field(default_factory=list)
    error: str = ""
    fallbacks: list[dict] = field(default_factory=list)
    duration: float = 0.0
    created: float = field(default_factory=time.time)
    cancel: threading.Event = field(default_factory=threading.Event)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "status": self.status, "done": self.done, "total": self.total,
            "progress": round(self.done / self.total, 3) if self.total else 0.0,
            "warnings": self.warnings, "error": self.error, "fallbacks": self.fallbacks,
            "engine": self.engine, "settings": self.settings.to_dict(), "duration": round(self.duration, 2),
        }


class JobManager:
    def __init__(self, service: Service, out_dir: Path, workers: int = 2):
        self.service = service
        self.out_dir = out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        self.pool = ThreadPoolExecutor(max_workers=workers)
        self.jobs: dict[str, Job] = {}

    def submit(self, user: str, text: str, engine: str, settings: VoiceSettings) -> Job:
        settings.clamp()
        est = self.service.estimate(text, engine, settings.voice_id)
        self.service.check_limit(user, est["chars"])
        job = Job(id=uuid.uuid4().hex, user=user, engine=engine, settings=settings, total=est["chunks"])
        self.jobs[job.id] = job
        self.pool.submit(self._run, job, text)
        return job

    def get(self, job_id: str, user: str) -> Job | None:
        job = self.jobs.get(job_id)
        return job if job and job.user == user else None

    def path(self, job: Job, fmt: str) -> Path:
        return self.out_dir / f"{job.id}.{fmt}"

    def _run(self, job: Job, text: str) -> None:
        if job.cancel.is_set():
            job.status = "cancelled"
            return
        job.status = "running"

        def progress(done: int, total: int) -> None:
            job.done, job.total = done, total

        try:
            samples, warnings = self.service.render(
                text, job.engine, job.settings, user=job.user, progress=progress, cancel=job.cancel)
            job.warnings = warnings
            self.path(job, "wav").write_bytes(audio.to_wav(samples))
            self.path(job, "mp3").write_bytes(audio.to_mp3(samples))
            job.duration = audio.duration(samples)
            job.status = "done"
        except Cancelled:
            job.status = "cancelled"
        except (EngineError, LimitExceeded, ValueError) as e:
            job.status = "failed"
            job.error = str(e)
            if isinstance(e, EngineError):
                job.fallbacks = self.service.fallbacks(job.engine, job.settings)
        except Exception:  # noqa: BLE001
            job.status = "failed"
            job.error = "Внутрішня помилка під час озвучення."
