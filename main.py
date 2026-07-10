"""FastAPI service for video background removal."""

from __future__ import annotations

import uuid
from pathlib import Path
from threading import Lock

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from processor import SUPPORTED_OUTPUT_FORMATS, _find_ffmpeg, process_video

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB

app = FastAPI(title="Video Background Remover API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs: dict[str, dict] = {}
jobs_lock = Lock()


def _set_job(job_id: str, **updates) -> None:
    with jobs_lock:
        jobs[job_id].update(updates)


def _cleanup_job_files(job_id: str) -> None:
    for folder in (UPLOAD_DIR, OUTPUT_DIR):
        for path in folder.glob(f"{job_id}*"):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


def _run_job(job_id: str, input_path: Path, output_format: str, bg_color: str) -> None:
    output_ext = ".webm" if output_format == "webm" else ".mp4"
    output_path = OUTPUT_DIR / f"{job_id}{output_ext}"

    def on_progress(current: int, total: int) -> None:
        if current == -1 and total == -1:
            _set_job(job_id, status="encoding", progress=0, total=0)
            return
        _set_job(job_id, progress=current, total=total, status="processing")

    try:
        process_video(
            str(input_path),
            str(output_path),
            output_format=output_format,
            bg_color=bg_color,
            progress_callback=on_progress,
        )
        _set_job(
            job_id,
            status="completed",
            output_filename=output_path.name,
            download_url=f"/api/jobs/{job_id}/download",
        )
    except Exception as exc:  # noqa: BLE001 - surface processing errors to client
        _set_job(job_id, status="failed", error=str(exc))
    finally:
        input_path.unlink(missing_ok=True)


def _ffmpeg_available() -> bool:
    return _find_ffmpeg() is not None


@app.get("/health")
def health() -> dict[str, bool | str]:
    return {"status": "ok", "ffmpeg_available": _ffmpeg_available()}


@app.post("/api/jobs")
async def create_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    output_format: str = Form("webm"),
    bg_color: str = Form("00FF00"),
) -> dict:
    if output_format not in SUPPORTED_OUTPUT_FORMATS:
        raise HTTPException(status_code=400, detail=f"Invalid output format: {output_format}")

    if output_format == "webm" and not _ffmpeg_available():
        raise HTTPException(
            status_code=400,
            detail="FFmpeg is required for transparent WebM. Install FFmpeg, or use Green screen MP4.",
        )

    if not file.filename:
        raise HTTPException(status_code=400, detail="A video file is required.")

    job_id = str(uuid.uuid4())
    suffix = Path(file.filename).suffix or ".mp4"
    input_path = UPLOAD_DIR / f"{job_id}{suffix}"

    size = 0
    try:
        with input_path.open("wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Video must be 100 MB or smaller.")
                buffer.write(chunk)
    except HTTPException:
        input_path.unlink(missing_ok=True)
        raise

    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0,
            "total": 0,
            "error": None,
            "output_filename": None,
            "download_url": None,
        }

    background_tasks.add_task(_run_job, job_id, input_path, output_format, bg_color)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@app.get("/api/jobs/{job_id}/download")
def download_job(job_id: str) -> FileResponse:
    with jobs_lock:
        job = jobs.get(job_id)

    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.get("status") != "completed" or not job.get("output_filename"):
        raise HTTPException(status_code=409, detail="Job is not completed yet.")

    output_path = OUTPUT_DIR / job["output_filename"]
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="Processed file not found.")

    media_type = "video/webm" if output_path.suffix == ".webm" else "video/mp4"
    return FileResponse(
        path=output_path,
        media_type=media_type,
        filename=f"no-bg-{job_id}{output_path.suffix}",
    )


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str) -> dict[str, str]:
    with jobs_lock:
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found.")
        jobs.pop(job_id, None)

    _cleanup_job_files(job_id)
    return {"status": "deleted"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
