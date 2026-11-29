"""Smart Piano backend (FastAPI)."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__
from .documents import SourceDocument, sniff_kind
from .jobs import JobManager
from .omr.base import OmrError, UnsupportedInputError
from .omr.registry import build_engines
from .schemas import EngineDto, ErrorDto, HealthDto, JobDto, result_to_dto

MAX_UPLOAD = int(os.environ.get("SMART_PIANO_MAX_UPLOAD_MB", "25")) * 1024 * 1024
EXT = {"pdf": ".pdf", "png": ".png", "jpeg": ".jpg"}

app = FastAPI(title="Smart Piano API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

engines = build_engines()
jobs = JobManager()


def _http(status: int, exc: OmrError) -> HTTPException:
    return HTTPException(status, detail={"code": exc.code, "message": exc.message, "details": exc.details})


@app.get("/api/health", response_model=HealthDto, response_model_by_alias=True)
def health() -> HealthDto:
    items = []
    for e in engines:
        a = e.availability()
        items.append(
            EngineDto(id=e.id, name=e.display_name, description=e.description, available=a.available,
                      version=a.version, reason=a.reason, hint=a.hint)
        )
    return HealthDto(status="ok", version=__version__, engines=items)


@app.post("/api/omr/jobs", status_code=202)
async def create_job(file: UploadFile = File(...), engine: str = Form("auto")) -> dict:
    jid, d = jobs.new_dir()
    try:
        # stream to disk with a hard size limit
        head = await file.read(16)
        kind = sniff_kind(head)
        if kind is None:
            raise _http(415, UnsupportedInputError("Unsupported file format. Upload a PDF, PNG or JPEG file."))
        path = d / f"upload{EXT[kind]}"
        size = len(head)
        with path.open("wb") as fh:
            fh.write(head)
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, detail={"code": "unsupported_input", "message": f"The file is larger than {MAX_UPLOAD // 1048576} MB."})
                fh.write(chunk)
        try:
            doc = SourceDocument.open(path)
        except OmrError as exc:
            raise _http(422 if exc.code == "corrupt_file" else 400, exc) from exc

        wanted = [e for e in engines if engine == "auto" or e.id == engine]
        if not wanted:
            raise HTTPException(400, detail={"code": "unsupported_input", "message": f"Unknown engine '{engine}'."})
        usable = [e for e in wanted if e.availability().available]
        if not usable:
            a = wanted[0].availability()
            msg = (
                f"{wanted[0].display_name} is not available: {a.reason}" if engine != "auto"
                else "No recognition engine is available on the server."
            )
            raise HTTPException(409, detail={"code": "engine_unavailable", "message": msg, "details": a.hint})
        jobs.submit(jid, d, doc, usable)
        return {"jobId": jid}
    except BaseException:
        import shutil

        if jobs.get(jid) is None:
            shutil.rmtree(d, ignore_errors=True)
        raise


def _dto(job) -> JobDto:
    err = None
    if job.error is not None:
        err = ErrorDto(code=job.error.code, message=job.error.message, details=job.error.details)
    res = None
    if job.result is not None:
        res = result_to_dto(job.result, job.engine_name or job.result.engine, f"/api/omr/jobs/{job.id}/midi")
    return JobDto(job_id=job.id, status=job.status, stage=job.stage, progress=job.progress, engine=job.engine, error=err, result=res)


@app.get("/api/omr/jobs/{job_id}", response_model=JobDto, response_model_by_alias=True)
def get_job(job_id: str) -> JobDto:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, detail="Unknown or expired job.")
    return _dto(job)


@app.delete("/api/omr/jobs/{job_id}", status_code=204)
def cancel_job(job_id: str) -> Response:
    jobs.cancel(job_id)
    return Response(status_code=204)


@app.get("/api/omr/jobs/{job_id}/midi")
def get_midi(job_id: str) -> Response:
    job = jobs.get(job_id)
    if job is None or job.midi is None:
        raise HTTPException(404, detail="No MIDI available for this job.")
    return Response(job.midi, media_type="audio/midi", headers={"Content-Disposition": 'attachment; filename="smart-piano.mid"'})


# Serve the built frontend (npm run build) when present, so one process can serve everything.
_dist = Path(__file__).resolve().parents[2] / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
