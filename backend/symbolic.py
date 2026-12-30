"""MP3 stems → coarse symbolic sketch (tempo, drums, bass) for prefab Strudel."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from strudel_emit import wav_duration_sec

logger = logging.getLogger(__name__)
_CHROMA_NAMES = ["c", "cs", "d", "ds", "e", "f", "fs", "g", "gs", "a", "as", "b"]
MAX_ANALYZE_SEC = 90.0


@dataclass
class SymbolicSketch:
    bpm: float
    cycles: int
    duration_sec: float
    drums: str
    bass: str
    onset_count: int


def fallback_sketch(stem_dir: Path, bpm: float = 120.0) -> SymbolicSketch:
    duration_sec = wav_duration_sec(stem_dir / "drums.wav")
    cpm = bpm / 4.0
    cycles = max(4, round(duration_sec / (60.0 / cpm)))
    return SymbolicSketch(
        bpm=bpm,
        cycles=cycles,
        duration_sec=duration_sec,
        drums="bd ~ sd ~, ~ hh*8",
        bass="a1 ~ e1 ~",
        onset_count=0,
    )


def safe_analyze_symbolic(stem_dir: Path) -> SymbolicSketch:
    try:
        return analyze_symbolic(stem_dir)
    except Exception:
        logger.exception("symbolic analysis failed, using fallback sketch")
        return fallback_sketch(stem_dir)


def _classify_onset(y: np.ndarray, sr: int, t: float) -> str:
    i = int(t * sr)
    window = y[i : i + 4096]
    if window.size < 1024:
        return "hh"
    spec = np.abs(np.fft.rfft(window * np.hanning(window.size)))
    freqs = np.fft.rfftfreq(window.size, 1 / sr)
    low = spec[freqs < 180].sum()
    mid = spec[(freqs >= 180) & (freqs < 2500)].sum()
    high = spec[freqs >= 2500].sum()
    total = low + mid + high + 1e-9
    if low / total > 0.42:
        return "bd"
    if high / total > 0.35:
        return "hh"
    return "sd"


def _drums_one_bar(y: np.ndarray, sr: int, bpm: float, onsets: np.ndarray) -> str:
    bar_sec = 240.0 / bpm
    sixteenth = 60.0 / bpm / 4.0
    grid: dict[int, set[str]] = defaultdict(set)
    for t in onsets:
        pos = float(t) % bar_sec
        slot = int(pos / sixteenth) % 16
        grid[slot].add(_classify_onset(y, sr, float(t)))

    def has(slot: int, kind: str) -> bool:
        return kind in grid.get(slot, set())

    onsets_per_bar = len(onsets) * (bar_sec / max(0.01, len(y) / sr))
    if onsets.size == 0:
        return "bd ~ sd ~, ~ hh*8"

    kick = has(0, "bd") or has(1, "bd") or has(2, "bd")
    kick |= any(has(i, "bd") for i in range(3))
    snare = any(has(i, "sd") for i in range(4, 8))
    snare |= has(12, "sd") or has(13, "sd")
    if not snare:
        snare = any(has(i, "sd") for i in range(8, 16))
    hat_dense = sum(1 for i in range(16) if has(i, "hh")) >= 6 or onsets_per_bar > 12

    if kick and snare:
        body = "bd ~ sd ~" if not has(0, "bd") else "bd*2 ~ sd ~"
    elif kick:
        body = "bd ~ ~ ~"
    elif snare:
        body = "~ ~ sd ~"
    else:
        body = "bd ~ sd ~"

    hats = "hh*16" if hat_dense else "~ hh*8" if onsets_per_bar > 6 else "~ hh ~ hh"
    return f"{body}, {hats}"


def _midi_to_strudel_note(midi: float) -> str | None:
    if not np.isfinite(midi) or midi < 24 or midi > 96:
        return None
    m = int(round(midi))
    octave = m // 12 - 1
    return f"{_CHROMA_NAMES[m % 12]}{octave}"


def _bass_root_from_chroma(y: np.ndarray, sr: int) -> str:
    import librosa

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    if chroma.size == 0:
        return "a1"
    root = int(np.argmax(chroma.mean(axis=1)))
    return f"{_CHROMA_NAMES[root]}1"


def _bass_one_bar(y: np.ndarray, sr: int, bpm: float) -> str:
    import librosa

    f0, voiced_flag, _ = librosa.pyin(y, fmin=41, fmax=200, sr=sr)
    beat_sec = 60.0 / bpm
    duration = len(y) / sr
    parts: list[str] = []
    for beat in range(4):
        t0 = beat * beat_sec
        if t0 >= duration:
            parts.append("~")
            continue
        i0 = int(t0 * sr)
        i1 = int(min(duration, t0 + beat_sec) * sr)
        seg_f0 = f0[i0:i1] if f0 is not None else None
        if seg_f0 is None or seg_f0.size == 0:
            parts.append("~")
            continue
        mask = np.isfinite(seg_f0)
        if voiced_flag is not None:
            mask &= voiced_flag[i0:i1]
        if not mask.any():
            parts.append("~")
            continue
        note = _midi_to_strudel_note(float(np.median(seg_f0[mask])))
        parts.append(note if note else "~")

    if all(p == "~" for p in parts):
        root = _bass_root_from_chroma(y, sr)
        return f"{root} ~ {root} ~"
    return " ".join(parts)


def analyze_symbolic(stem_dir: Path) -> SymbolicSketch:
    import gc
    import librosa

    drums_path = stem_dir / "drums.wav"
    bass_path = stem_dir / "bass.wav"
    duration_sec = wav_duration_sec(drums_path)

    y_d, sr = librosa.load(
        drums_path, mono=True, sr=22050, duration=MAX_ANALYZE_SEC, res_type="kaiser_fast"
    )

    tempo, _ = librosa.beat.beat_track(y=y_d, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])
    if not np.isfinite(bpm) or bpm < 60 or bpm > 200:
        bpm = 120.0

    onsets = librosa.onset.onset_detect(y=y_d, sr=sr, units="time", backtrack=True)
    drums = _drums_one_bar(y_d, sr, bpm, onsets)
    del y_d
    gc.collect()

    y_b, _ = librosa.load(
        bass_path, mono=True, sr=sr, duration=MAX_ANALYZE_SEC, res_type="kaiser_fast"
    )
    bass = _bass_one_bar(y_b, sr, bpm)
    del y_b
    gc.collect()

    cpm = bpm / 4.0
    cycles = max(4, round(duration_sec / (60.0 / cpm)))

    return SymbolicSketch(
        bpm=round(bpm, 1),
        cycles=cycles,
        duration_sec=duration_sec,
        drums=drums,
        bass=bass,
        onset_count=int(onsets.size),
    )