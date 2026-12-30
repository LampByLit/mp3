"""Public stem URLs on disk (survives until TTL; no in-memory registry)."""

from __future__ import annotations

import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from strudel_emit import STEM_KEYS

JOBS_ROOT = Path(tempfile.gettempdir()) / "mp3strudel-jobs"
TTL_SEC = 60 * 60  # 1 hour
_JOB_ID = re.compile(r"^[a-f0-9]{32}$")


def _ensure_root() -> None:
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)


def _sweep() -> None:
    if not JOBS_ROOT.is_dir():
        return
    now = time.time()
    for job_dir in list(JOBS_ROOT.iterdir()):
        if not job_dir.is_dir() or not _JOB_ID.match(job_dir.name):
            continue
        marker = job_dir / "stems" / "drums.wav"
        if not marker.is_file():
            shutil.rmtree(job_dir, ignore_errors=True)
            continue
        if now - marker.stat().st_mtime > TTL_SEC:
            shutil.rmtree(job_dir, ignore_errors=True)


def create_job(stem_dir: Path) -> str:
    _sweep()
    _ensure_root()
    job_id = uuid.uuid4().hex
    dest = JOBS_ROOT / job_id / "stems"
    dest.mkdir(parents=True)
    for name in STEM_KEYS:
        shutil.copy2(stem_dir / f"{name}.wav", dest / f"{name}.wav")
    return job_id


def job_stem_path(job_id: str, filename: str) -> Path | None:
    if not _JOB_ID.match(job_id):
        return None
    _sweep()
    safe = Path(filename).name
    path = JOBS_ROOT / job_id / "stems" / safe
    return path if path.is_file() else None


def hosted_sample_urls(public_origin: str, job_id: str) -> dict[str, str]:
    base = public_origin.rstrip("/")
    return {key: f"{base}/api/jobs/{job_id}/stems/{key}.wav" for key in STEM_KEYS}


def manifest_url(public_origin: str, job_id: str) -> str:
    base = public_origin.rstrip("/")
    return f"{base}/api/jobs/{job_id}/strudel.json"