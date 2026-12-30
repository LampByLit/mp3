"""MP3 → demix → Strudel zip + copypasta. Stateless; temp dirs deleted each request."""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from pipeline import DEFAULT_BPM, process_upload
from strudel_emit import build_player_code

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

app = FastAPI(title="MP3 → Strudel", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_SAFE_NAME = re.compile(r"[^\w\-.]+", re.UNICODE)


def _slug(name: str) -> str:
    base = Path(name).stem or "track"
    return _SAFE_NAME.sub("-", base).strip("-")[:80] or "track"


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/convert")
async def convert(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename:
        raise HTTPException(400, "Missing filename")
    lower = file.filename.lower()
    if not (lower.endswith(".mp3") or lower.endswith(".wav") or lower.endswith(".m4a")):
        raise HTTPException(400, "Use MP3, WAV, or M4A")

    title = Path(file.filename).stem
    tmp = Path(tempfile.mkdtemp(prefix="mp3strudel-"))
    try:
        suffix = Path(file.filename).suffix or ".mp3"
        dest = tmp / f"input{suffix}"
        data = await file.read()
        if len(data) > 80 * 1024 * 1024:
            raise HTTPException(413, "Max upload 80 MB for now")
        dest.write_bytes(data)

        zip_bytes, copy_code, duration_sec, cycles = process_upload(
            dest, title=title, bpm=DEFAULT_BPM
        )
        import base64

        return JSONResponse(
            {
                "title": title,
                "bpm": DEFAULT_BPM,
                "cycles": cycles,
                "durationSec": round(duration_sec, 2),
                "code": copy_code,
                "zipBase64": base64.standard_b64encode(zip_bytes).decode("ascii"),
                "zipName": f"{_slug(file.filename)}-strudel.zip",
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.post("/api/player-code")
async def player_code(body: dict) -> JSONResponse:
    """Build Strudel with blob/http URLs for the embedded player."""
    urls = body.get("sampleUrls") or {}
    bpm = float(body.get("bpm") or DEFAULT_BPM)
    cycles = int(body.get("cycles") or 32)
    title = str(body.get("title") or "Imported track")
    if not all(k in urls for k in ("drums", "bass", "other", "vocals")):
        raise HTTPException(400, "sampleUrls must include drums, bass, other, vocals")
    code = build_player_code(urls, bpm=bpm, title=title, cycles=cycles)
    return JSONResponse({"code": code})


if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")