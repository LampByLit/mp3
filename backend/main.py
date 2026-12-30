"""MP3 → demix → Strudel. End users get working HTTPS stem URLs + playable code."""

from __future__ import annotations

import base64
import json
import queue
import re
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pipeline import DEFAULT_BPM, build_zip, process_upload
from stem_jobs import TTL_SEC, create_job, hosted_sample_urls, job_stem_path, manifest_url
from strudel_emit import build_player_code, build_strudel_json
from symbolic import safe_analyze_symbolic
from strudel_symbolic_emit import emit_symbolic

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


def _public_origin(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    if not host:
        return str(request.base_url).rstrip("/")
    return f"{proto}://{host}"


def _validate_upload(filename: str | None) -> None:
    if not filename:
        raise HTTPException(400, "Missing filename")
    lower = filename.lower()
    if not (lower.endswith(".mp3") or lower.endswith(".wav") or lower.endswith(".m4a")):
        raise HTTPException(400, "Use MP3, WAV, or M4A")


def _finish_conversion(
    request: Request,
    *,
    title: str,
    slug: str,
    stem_dir: Path,
    duration_sec: float,
    cycles: int,
) -> dict:
    origin = _public_origin(request)
    job_id = create_job(stem_dir)
    urls = hosted_sample_urls(origin, job_id)

    sketch = safe_analyze_symbolic(stem_dir)
    code = emit_symbolic(sketch, title=title)

    zip_bytes = build_zip(
        stem_dir,
        title=title,
        bpm=sketch.bpm,
        cycles=sketch.cycles,
        duration_sec=sketch.duration_sec,
        hosted_urls=None,
        samples_manifest_url=None,
        symbolic_code=code,
    )
    return {
        "title": title,
        "bpm": sketch.bpm,
        "cycles": sketch.cycles,
        "durationSec": round(sketch.duration_sec, 2),
        "mode": "symbolic",
        "code": code,
        "playCode": code,
        "jobId": job_id,
        "stemUrls": urls,
        "stemsExpireSec": TTL_SEC,
        "zipBase64": base64.standard_b64encode(zip_bytes).decode("ascii"),
        "zipName": f"{slug}-strudel.zip",
    }


@app.get("/api/health")
def health() -> dict[str, object]:
    checks: dict[str, object] = {"status": "ok", "frontend": FRONTEND.is_dir()}
    try:
        import librosa  # noqa: F401

        checks["librosa"] = True
    except Exception as exc:
        checks["librosa"] = False
        checks["librosaError"] = str(exc)
    return checks


@app.get("/api/jobs/{job_id}/stems/{filename}")
def serve_stem(job_id: str, filename: str) -> FileResponse:
    path = job_stem_path(job_id, filename)
    if path is None:
        raise HTTPException(404, "Stem expired or not found — convert again")
    return FileResponse(
        path,
        media_type="audio/wav",
        filename=filename,
        headers={"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/jobs/{job_id}/strudel.json")
def serve_job_manifest(job_id: str, request: Request) -> JSONResponse:
    if job_stem_path(job_id, "drums.wav") is None:
        raise HTTPException(404, "Stem job expired or not found — convert again")
    origin = _public_origin(request)
    base = f"{origin}/api/jobs/{job_id}/stems/"
    body = build_strudel_json(base)
    return JSONResponse(body, headers={"Access-Control-Allow-Origin": "*"})


@app.post("/api/convert")
async def convert(request: Request, file: UploadFile = File(...)) -> JSONResponse:
    _validate_upload(file.filename)
    title = Path(file.filename).stem
    slug = _slug(file.filename)
    tmp = Path(tempfile.mkdtemp(prefix="mp3strudel-"))
    try:
        suffix = Path(file.filename).suffix or ".mp3"
        dest = tmp / f"input{suffix}"
        data = await file.read()
        if len(data) > 80 * 1024 * 1024:
            raise HTTPException(413, "Max upload 80 MB for now")
        dest.write_bytes(data)

        duration_sec, cycles, stem_dir = process_upload(dest, title=title, bpm=DEFAULT_BPM)
        payload = _finish_conversion(
            request,
            title=title,
            slug=slug,
            stem_dir=stem_dir,
            duration_sec=duration_sec,
            cycles=cycles,
        )
        return JSONResponse(payload)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.post("/api/convert/stream")
async def convert_stream(request: Request, file: UploadFile = File(...)) -> StreamingResponse:
    _validate_upload(file.filename)
    title = Path(file.filename).stem
    slug = _slug(file.filename)
    data = await file.read()
    if len(data) > 80 * 1024 * 1024:
        raise HTTPException(413, "Max upload 80 MB for now")

    tmp = Path(tempfile.mkdtemp(prefix="mp3strudel-"))
    suffix = Path(file.filename).suffix or ".mp3"
    dest = tmp / f"input{suffix}"
    dest.write_bytes(data)
    origin_request = request

    events: queue.Queue[str | None] = queue.Queue()

    def push(obj: dict) -> None:
        events.put(json.dumps(obj) + "\n")

    def worker() -> None:
        try:
            push(
                {
                    "event": "progress",
                    "pct": 8,
                    "stage": "prepare",
                    "message": "File received — starting pipeline…",
                }
            )

            def on_progress(pct: int, stage: str, message: str) -> None:
                push(
                    {
                        "event": "progress",
                        "pct": min(99, pct),
                        "stage": stage,
                        "message": message,
                    }
                )

            duration_sec, cycles, stem_dir = process_upload(
                dest, title=title, bpm=DEFAULT_BPM, on_progress=on_progress
            )
            push(
                {
                    "event": "done",
                    "pct": 100,
                    **_finish_conversion(
                        origin_request,
                        title=title,
                        slug=slug,
                        stem_dir=stem_dir,
                        duration_sec=duration_sec,
                        cycles=cycles,
                    ),
                }
            )
        except Exception as e:
            push({"event": "error", "message": str(e)})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            events.put(None)

    threading.Thread(target=worker, daemon=True).start()

    def stream():
        while True:
            item = events.get()
            if item is None:
                break
            yield item

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.post("/api/player-code")
async def player_code(body: dict) -> JSONResponse:
    """Legacy: same as playCode in /convert response."""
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