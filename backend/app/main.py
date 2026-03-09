"""
Video & Audio Accessibility Transcriber — Backend
Stack: FastAPI + BackgroundTasks + Redis + Whisper + ffmpeg + GPT-4o Vision
Architecture: routes → controllers → services → repositories
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uuid, os
from app.services.transcribe_service import TranscribeService, detect_media_type
from app.repositories.job_repository import JobRepository

app = FastAPI(title="Accessible Media Transcriber", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:3000")],
    allow_methods=["*"],
    allow_headers=["*"],
)

job_repo = JobRepository()
transcribe_svc = TranscribeService(job_repo)

UPLOAD_DIR   = "/tmp/transcriber_uploads"
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024   # 2GB

ACCEPTED_MIME_TYPES = {
    # Video
    "video/mp4", "video/quicktime", "video/x-msvideo", "video/webm",
    "video/x-matroska", "video/mpeg", "video/3gpp",
    # Audio
    "audio/mpeg", "audio/mp3", "audio/mp4", "audio/wav", "audio/x-wav",
    "audio/ogg", "audio/flac", "audio/aac", "audio/webm", "audio/x-m4a",
    "audio/opus", "audio/wma", "audio/x-ms-wma",
}

os.makedirs(UPLOAD_DIR, exist_ok=True)


@app.post("/api/v1/transcribe")
async def create_transcription_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    """
    Controller: validate → persist → dispatch pipeline.
    Accepts both video and audio files.
    Business logic lives entirely in TranscribeService.
    """
    mime = file.content_type or ""

    if mime not in ACCEPTED_MIME_TYPES:
        raise HTTPException(status_code=422, detail={
            "success": False,
            "error": {
                "code": "INVALID_FILE_TYPE",
                "message": f"Unsupported file type '{mime}'. Upload a video or audio file.",
            },
        })

    media_type = detect_media_type(mime, file.filename or "")
    job_id     = str(uuid.uuid4())
    dest       = os.path.join(UPLOAD_DIR, f"{job_id}_{file.filename}")

    # Stream to disk in 1MB chunks — never fully buffer large files in memory
    with open(dest, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)

    if os.path.getsize(dest) > MAX_FILE_SIZE:
        os.remove(dest)
        raise HTTPException(status_code=413, detail={
            "success": False,
            "error": {"code": "FILE_TOO_LARGE", "message": "Max file size is 2GB."},
        })

    job_repo.create(job_id, {
        "file":          dest,
        "original_name": file.filename,
        "media_type":    media_type,
    })

    background_tasks.add_task(
        transcribe_svc.run_pipeline, job_id, dest, media_type
    )

    return JSONResponse({"success": True, "data": {"jobId": job_id, "mediaType": media_type}})


@app.get("/api/v1/transcribe/{job_id}/status")
def get_job_status(job_id: str):
    job = job_repo.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail={
            "success": False,
            "error": {"code": "JOB_NOT_FOUND", "message": "Job does not exist."},
        })
    return {"success": True, "data": job}


@app.get("/healthz")
def health():
    return {"status": "ok"}
