"""Demucs separation and zip bundle assembly."""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path

from strudel_emit import STEM_KEYS, wav_duration_sec, cycles_for_duration, write_bundle_files

DEFAULT_BPM = 120.0
_DEMUCS_PCT = re.compile(r"(\d+)%\|")


def _resolve_stem_dir(out_root: Path) -> Path:
    model_dir = out_root / "htdemucs"
    if not model_dir.is_dir():
        children = list(out_root.iterdir())
        if len(children) == 1 and children[0].is_dir():
            model_dir = children[0]
        else:
            raise RuntimeError(f"Unexpected Demucs output under {out_root}")
    track_dirs = [p for p in model_dir.iterdir() if p.is_dir()]
    if not track_dirs:
        raise RuntimeError(f"No stem folder under {model_dir}")
    stem_dir = track_dirs[0]
    for name in STEM_KEYS:
        wav = stem_dir / f"{name}.wav"
        if not wav.is_file():
            raise RuntimeError(f"Missing stem: {wav}")
    return stem_dir


def run_demucs(
    input_path: Path,
    work_dir: Path,
    on_progress: Callable[[int, str], None] | None = None,
) -> Path:
    """Run Demucs; return folder containing drums.wav, bass.wav, other.wav, vocals.wav."""
    out_root = work_dir / "demucs_out"
    out_root.mkdir(parents=True, exist_ok=True)
    cmd = [
        "python",
        "-m",
        "demucs.separate",
        "-n",
        "htdemucs",
        "--out",
        str(out_root),
        str(input_path),
    ]
    if on_progress:
        on_progress(0, "Loading model and separating stems…")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert proc.stderr is not None
    stderr_tail: list[str] = []
    for line in proc.stderr:
        stderr_tail.append(line.rstrip())
        if len(stderr_tail) > 40:
            stderr_tail.pop(0)
        m = _DEMUCS_PCT.search(line)
        if m and on_progress:
            on_progress(int(m.group(1)), line.strip()[:140])
        elif on_progress and line.strip():
            low = line.lower()
            if "download" in low or "loading" in low:
                on_progress(0, line.strip()[:140])
    proc.wait()
    if proc.returncode != 0:
        detail = "\n".join(stderr_tail)
        raise RuntimeError(
            f"Demucs failed (code {proc.returncode}):\n{detail}"
        )
    return _resolve_stem_dir(out_root)


def build_zip(
    stem_dir: Path,
    title: str,
    bpm: float = DEFAULT_BPM,
    cycles: int = 32,
    duration_sec: float = 0.0,
    hosted_urls: dict[str, str] | None = None,
    samples_manifest_url: str | None = None,
    symbolic_code: str | None = None,
) -> bytes:
    bundle = stem_dir.parent / "bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)
    stems_dest = bundle / "stems"
    stems_dest.mkdir()
    for name in STEM_KEYS:
        shutil.copy2(stem_dir / f"{name}.wav", stems_dest / f"{name}.wav")
    write_bundle_files(
        bundle,
        bpm=bpm,
        title=title,
        cycles=cycles,
        duration_sec=duration_sec,
        hosted_urls=hosted_urls,
        samples_manifest_url=samples_manifest_url,
        symbolic_code=symbolic_code,
    )
    readme = bundle / "README.txt"
    readme.write_text(
        "song.strudel.js — paste into https://strudel.cc (set BASE to your hosted stems/ URL)\n"
        "strudel.json — sample map; use with samples('YOUR_BASE_URL/strudel.json') if preferred\n"
        "stems/ — upload these WAVs anywhere public (or use @strudel/sampler locally)\n",
        encoding="utf-8",
    )
    zip_path = stem_dir.parent / "song.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in bundle.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(bundle).as_posix())
    return zip_path.read_bytes()


ProgressFn = Callable[[int, str, str], None]


def process_upload(
    input_path: Path,
    title: str,
    bpm: float = DEFAULT_BPM,
    on_progress: ProgressFn | None = None,
) -> tuple[float, int, Path]:
    def emit(pct: int, stage: str, message: str) -> None:
        if on_progress:
            on_progress(pct, stage, message)

    work = input_path.parent

    def demucs_progress(demucs_pct: int, message: str) -> None:
        # Map Demucs 0–100 → overall 12–88
        overall = 12 + int(demucs_pct * 0.76)
        emit(overall, "demucs", message or f"Separating stems… {demucs_pct}%")

    emit(10, "demucs", "Starting Demucs (CPU — often several minutes)…")
    stem_dir = run_demucs(input_path, work, on_progress=demucs_progress)
    emit(89, "packaging", "Measuring stems and writing Strudel…")
    duration_sec = wav_duration_sec(stem_dir / "drums.wav")
    cycles = cycles_for_duration(duration_sec, bpm)
    emit(93, "packaging", "Preparing download…")
    emit(98, "packaging", "Finishing…")
    return duration_sec, cycles, stem_dir