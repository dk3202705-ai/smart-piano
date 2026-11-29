"""In-memory recognition jobs run on a small thread pool."""
from __future__ import annotations

import logging
import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .documents import SourceDocument
from .omr.base import OmrEngine, OmrError, RecognitionResult, UnsupportedSheetError, RecognitionFailedError
from .omr.midi_writer import result_to_midi

log = logging.getLogger(__name__)
JOB_TTL_SEC = 3600


class JobCancelled(Exception):
    pass


@dataclass
class Job:
    id: str
    dir: Path
    doc: SourceDocument
    engines: list[OmrEngine]
    status: str = "queued"
    stage: str = "Queued"
    progress: float = 0.0
    engine: Optional[str] = None
    error: Optional[OmrError] = None
    result: Optional[RecognitionResult] = None
    engine_name: str = ""
    midi: Optional[bytes] = None
    cancelled: bool = False
    created: float = field(default_factory=time.time)


class JobManager:
    def __init__(self, workers: int = 2):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="omr")
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._root = Path(tempfile.mkdtemp(prefix="smart-piano-"))

    def new_dir(self) -> tuple[str, Path]:
        jid = uuid.uuid4().hex
        d = self._root / jid
        d.mkdir()
        return jid, d

    def submit(self, jid: str, d: Path, doc: SourceDocument, engines: list[OmrEngine]) -> Job:
        self._gc()
        job = Job(id=jid, dir=d, doc=doc, engines=engines)
        with self._lock:
            self._jobs[jid] = job
        self._pool.submit(self._run, job)
        return job

    def get(self, jid: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(jid)

    def cancel(self, jid: str) -> bool:
        job = self.get(jid)
        if not job:
            return False
        job.cancelled = True
        return True

    def _gc(self) -> None:
        now = time.time()
        with self._lock:
            old = [j for j in self._jobs.values() if now - j.created > JOB_TTL_SEC]
            for j in old:
                self._jobs.pop(j.id, None)
        for j in old:
            shutil.rmtree(j.dir, ignore_errors=True)

    def _run(self, job: Job) -> None:
        job.status = "running"
        errors: list[tuple[OmrEngine, OmrError]] = []

        def progress_for(base: float, span: float):
            def cb(stage: str, frac: float) -> None:
                if job.cancelled:
                    raise JobCancelled()
                job.stage = stage
                job.progress = min(0.99, base + span * max(0.0, min(1.0, frac)))
            return cb

        try:
            for i, engine in enumerate(job.engines):
                job.engine = engine.id
                job.engine_name = engine.display_name
                try:
                    result = engine.recognize(job.doc, progress_for(0.02, 0.96))
                except (UnsupportedSheetError, RecognitionFailedError) as exc:
                    errors.append((engine, exc))
                    if i + 1 < len(job.engines):
                        continue  # "auto" mode: try the next engine; the fallback is reported as a warning
                    raise
                for prev, exc in errors:
                    result.warnings.insert(0, f"{prev.display_name} could not read this file ({exc.message}); this result comes from {engine.display_name}.")
                job.result = result
                job.midi = result_to_midi(result)
                job.status, job.stage, job.progress = "done", "Recognition complete", 1.0
                return
        except JobCancelled:
            job.status, job.stage = "failed", "Cancelled"
            job.error = OmrError("Recognition was cancelled.")
            job.error.code = "cancelled"
        except OmrError as exc:
            job.status, job.error = "failed", exc
        except Exception as exc:  # noqa: BLE001 - never leak a stack trace as a fake success
            log.exception("Unexpected recognition failure")
            job.status = "failed"
            job.error = RecognitionFailedError("Recognition crashed unexpectedly.", f"{type(exc).__name__}: {exc}")
