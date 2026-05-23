from pathlib import Path
from threading import Thread

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from .transcriber import DEFAULT_CHUNK_MINUTES, DEFAULT_COMPUTE_TYPE, DEFAULT_DEVICE, DEFAULT_MODEL, OUTPUT_DIR, UPLOAD_DIR, store, transcribe_job

app = FastAPI(title="Transcribe Faster Whisper App")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/jobs")
async def create_job(
    file: UploadFile = File(...),
    model: str = Form(DEFAULT_MODEL),
    chunk_minutes: int = Form(DEFAULT_CHUNK_MINUTES),
    device: str = Form(DEFAULT_DEVICE),
    compute_type: str = Form(DEFAULT_COMPUTE_TYPE),
):
    job = store.create(file.filename or "media")
    safe_name = Path(file.filename or "media").name
    upload_path = UPLOAD_DIR / f"{job.id}_{safe_name}"

    with upload_path.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)

    thread = Thread(
        target=transcribe_job,
        args=(job.id, upload_path, model, chunk_minutes, device, compute_type),
        daemon=True,
    )
    thread.start()
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    try:
        job = store.get(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return job.__dict__


@app.get("/api/jobs/{job_id}/download/{kind}")
def download(job_id: str, kind: str):
    try:
        job = store.get(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Job introuvable")
    if kind not in job.downloads:
        raise HTTPException(status_code=404, detail="Format introuvable")
    path = OUTPUT_DIR / job_id / job.downloads[kind]
    if not path.exists():
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return FileResponse(path, filename=path.name)
