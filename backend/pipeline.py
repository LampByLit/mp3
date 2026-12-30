"""Demucs separation and zip bundle assembly."""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

from strudel_emit import STEM_KEYS, wav_duration_sec, cycles_for_duration, build_copypasta_code, write_bundle_files

DEFAULT_BPM = 120.0


def run_demucs(input_path: Path, work_dir: Path) -> Path:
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
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Demucs failed (code {proc.returncode}):\n{proc.stderr or proc.stdout}"
        )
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


def build_zip(
    stem_dir: Path,
    title: str,
    bpm: float = DEFAULT_BPM,
    cycles: int = 32,
    duration_sec: float = 0.0,
) -> bytes:
    bundle = stem_dir.parent / "bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)
    stems_dest = bundle / "stems"
    stems_dest.mkdir()
    for name in STEM_KEYS:
        shutil.copy2(stem_dir / f"{name}.wav", stems_dest / f"{name}.wav")
    write_bundle_files(bundle, bpm=bpm, title=title, cycles=cycles, duration_sec=duration_sec)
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


def process_upload(
    input_path: Path, title: str, bpm: float = DEFAULT_BPM
) -> tuple[bytes, str, float, int]:
    work = input_path.parent
    stem_dir = run_demucs(input_path, work)
    duration_sec = wav_duration_sec(stem_dir / "drums.wav")
    cycles = cycles_for_duration(duration_sec, bpm)
    code = build_copypasta_code(
        bpm=bpm, title=title, cycles=cycles, duration_sec=duration_sec
    )
    zip_bytes = build_zip(
        stem_dir, title=title, bpm=bpm, cycles=cycles, duration_sec=duration_sec
    )
    return zip_bytes, code, duration_sec, cycles