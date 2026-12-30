"""Short-lived public URLs so strudel.cc can load stems without user hosting."""

from __future__ import annotations

import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path

from strudel_emit import STEM_KEYS

JOBS_ROOT = Path(tempfile.gettempdir()) / "mp3strudel-jobs"
TTL_SEC = 60 * 60  # 1 hour

_lock = threading.Lock()
_jobs: dict[str, float] = {}  # job_id -> expires_at (monotonic)


def _ensure_root() -> None:
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)


def _sweep() -> None:
    now = time.monotonic()
    with _lock:
        expired = [jid for jid, exp in _jobs.items() if exp <= now]
        for jid in expired:
            _jobs.pop(jid, None)
            path = JOBS_ROOT / jid
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)


def create_job(stem_dir: Path) -> str:
    """Copy demucs stems into a new job folder; return job id."""
    _sweep()
    _ensure_root()
    job_id = uuid.uuid4().hex
    dest = JOBS_ROOT / job_id / "stems"
    dest.mkdir(parents=True)
    for name in STEM_KEYS:
        shutil.copy2(stem_dir / f"{name}.wav", dest / f"{name}.wav")
    with _lock:
        _jobs[job_id] = time.monotonic() + TTL_SEC
    return job_id


def job_stem_path(job_id: str, filename: str) -> Path | None:
    _sweep()
    with _lock:
        exp = _jobs.get(job_id)
    if exp is None or exp <= time.monotonic():
        return None
    safe = Path(filename).name
    path = JOBS_ROOT / job_id / "stems" / safe
    return path if path.is_file() else None


def hosted_sample_urls(public_origin: str, job_id: str) -> dict[str, str]:
    base = public_origin.rstrip("/")
    urls: dict[str, str] = {}
    for key in STEM_KEYS:
        urls[key] = f"{base}/api/jobs/{job_id}/stems/{key}.wav"
    return urls