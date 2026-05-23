import json
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from threading import Lock
from typing import Dict, List, Optional

from faster_whisper import WhisperModel

DEFAULT_MODEL = "turbo"
DEFAULT_CHUNK_MINUTES = 15
DEFAULT_DEVICE = "cpu"
DEFAULT_COMPUTE_TYPE = "int8"

INITIAL_PROMPT = (
    "Réunion multilingue en français, néerlandais et anglais. "
    "Conserver la langue originale de chaque intervention. "
    "Ne pas traduire."
)

UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("outputs")
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


def format_seconds(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "?"
    return str(timedelta(seconds=int(seconds)))


def check_command_exists(command: str) -> None:
    if shutil.which(command) is None:
        raise RuntimeError(f"Commande introuvable : {command}. Installe ffmpeg et ajoute-le au PATH Windows.")


def get_media_duration(file_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe a échoué : {result.stderr}")
    return float(result.stdout.strip())


def extract_audio_chunk(input_file: Path, output_file: Path, start_seconds: float, duration_seconds: float) -> None:
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-ss", str(start_seconds), "-t", str(duration_seconds), "-i", str(input_file),
        "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", "-y", str(output_file),
    ]
    subprocess.run(cmd, check=True)


def srt_timestamp(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours = millis // 3_600_000
    millis %= 3_600_000
    minutes = millis // 60_000
    millis %= 60_000
    secs = millis // 1000
    millis %= 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def vtt_timestamp(seconds: float) -> str:
    return srt_timestamp(seconds).replace(",", ".")


def write_exports(job_dir: Path, base_name: str, segments: List[dict]) -> Dict[str, str]:
    plain = " ".join(s["text"].strip() for s in segments if s["text"].strip()).strip()
    timestamp_lines = [f"[{format_seconds(s['start'])} - {format_seconds(s['end'])}] {s['text'].strip()}" for s in segments]

    files = {
        "txt": job_dir / f"{base_name}.txt",
        "timestamp_txt": job_dir / f"{base_name}_timestamps.txt",
        "srt": job_dir / f"{base_name}.srt",
        "vtt": job_dir / f"{base_name}.vtt",
        "json": job_dir / f"{base_name}.json",
    }

    files["txt"].write_text(plain, encoding="utf-8")
    files["timestamp_txt"].write_text("\n".join(timestamp_lines), encoding="utf-8")

    srt_blocks = []
    for i, seg in enumerate(segments, start=1):
        srt_blocks.append(f"{i}\n{srt_timestamp(seg['start'])} --> {srt_timestamp(seg['end'])}\n{seg['text'].strip()}")
    files["srt"].write_text("\n\n".join(srt_blocks), encoding="utf-8")

    vtt_blocks = ["WEBVTT", ""]
    for seg in segments:
        vtt_blocks.append(f"{vtt_timestamp(seg['start'])} --> {vtt_timestamp(seg['end'])}\n{seg['text'].strip()}\n")
    files["vtt"].write_text("\n".join(vtt_blocks), encoding="utf-8")

    files["json"].write_text(json.dumps({"segments": segments}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {key: path.name for key, path in files.items()}


@dataclass
class Job:
    id: str
    filename: str
    status: str = "queued"
    progress: float = 0.0
    eta: str = "?"
    elapsed: str = "0:00:00"
    current_step: str = "En attente"
    error: Optional[str] = None
    downloads: Dict[str, str] = field(default_factory=dict)


class JobStore:
    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}
        self._lock = Lock()

    def create(self, filename: str) -> Job:
        job = Job(id=str(uuid.uuid4()), filename=filename)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def update(self, job_id: str, **kwargs) -> None:
        with self._lock:
            job = self._jobs[job_id]
            for key, value in kwargs.items():
                setattr(job, key, value)

    def get(self, job_id: str) -> Job:
        with self._lock:
            return self._jobs[job_id]


store = JobStore()


def transcribe_job(job_id: str, video_path: Path, model_name: str, chunk_minutes: int, device: str, compute_type: str) -> None:
    start_global = time.time()
    try:
        check_command_exists("ffmpeg")
        check_command_exists("ffprobe")
        duration = get_media_duration(video_path)
        chunk_seconds = chunk_minutes * 60
        total_chunks = max(1, int((duration + chunk_seconds - 1) // chunk_seconds))
        base_name = video_path.stem
        job_dir = OUTPUT_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        store.update(job_id, status="running", current_step="Chargement du modèle", progress=0.0)
        model = WhisperModel(model_name, device=device, compute_type=compute_type)

        all_segments: List[dict] = []
        processed_chunks = 0
        with tempfile.TemporaryDirectory(prefix="whisper_chunks_") as temp_dir:
            temp_dir_path = Path(temp_dir)
            for index in range(total_chunks):
                chunk_start = index * chunk_seconds
                current_chunk_duration = min(chunk_seconds, max(0, duration - chunk_start))
                if current_chunk_duration <= 0:
                    break

                chunk_file = temp_dir_path / f"chunk_{index + 1:04d}.wav"
                store.update(job_id, current_step=f"Extraction audio chunk {index + 1}/{total_chunks}")
                extract_audio_chunk(video_path, chunk_file, chunk_start, current_chunk_duration)

                store.update(job_id, current_step=f"Transcription chunk {index + 1}/{total_chunks}")
                segments, info = model.transcribe(
                    str(chunk_file),
                    task="transcribe",
                    initial_prompt=INITIAL_PROMPT,
                    language=None,
                    vad_filter=False,
                    beam_size=5,
                )

                for seg in segments:
                    text = seg.text.strip()
                    if text:
                        all_segments.append({
                            "start": round(chunk_start + seg.start, 3),
                            "end": round(chunk_start + seg.end, 3),
                            "text": text,
                        })

                processed_chunks += 1
                elapsed = time.time() - start_global
                avg = elapsed / processed_chunks
                eta_seconds = avg * (total_chunks - processed_chunks)
                store.update(
                    job_id,
                    progress=round(processed_chunks / total_chunks * 100, 1),
                    elapsed=format_seconds(elapsed),
                    eta=format_seconds(eta_seconds),
                )

        downloads = write_exports(job_dir, base_name, all_segments)
        store.update(job_id, status="done", progress=100.0, eta="0:00:00", current_step="Terminé", downloads=downloads)
    except Exception as exc:
        store.update(job_id, status="error", error=str(exc), current_step="Erreur")
