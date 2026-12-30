"""MP3 stems → coarse symbolic sketch (tempo, drums, bass) for prefab Strudel."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np


@dataclass
class SymbolicSketch:
    bpm: float
    cycles: int
    duration_sec: float
    drums: str  # mini-notation fragment for one cycle
    bass: str  # mini-notation one cycle (4 beats)
    onset_count: int


def _slot_token(labels: list[str]) -> str:
    if not labels:
        return "~"
    kinds = []
    for k in ("bd", "sd", "hh"):
        if k in labels:
            kinds.append(k)
    if not kinds:
        return "~"
    if len(kinds) == 1:
        return kinds[0]
    return "[" + " ".join(kinds) + "]"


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
    if low / total > 0.45:
        return "bd"
    if high / total > 0.38:
        return "hh"
    return "sd"


def _drums_one_bar(y: np.ndarray, sr: int, bpm: float, onsets: np.ndarray) -> str:
    bar_sec = 240.0 / bpm
    sixteenth = 60.0 / bpm / 4.0
    hits: dict[int, list[str]] = defaultdict(list)
    for t in onsets:
        pos = float(t) % bar_sec
        slot = int(pos / sixteenth) % 16
        hits[slot].append(_classify_onset(y, sr, float(t)))

    if not onsets.size:
        return "bd ~ sd ~, ~ hh*4"

    layer1 = " ".join(_slot_token(hits.get(i, [])) for i in range(0, 16, 2))
    layer2_parts = []
    for i in range(1, 16, 2):
        tok = _slot_token(hits.get(i, []))
        layer2_parts.append("hh" if tok in ("hh", "~") and hits.get(i) else tok)
    if sum(1 for p in layer2_parts if p == "hh") >= 4:
        layer2 = "~ hh*4 ~ hh*4" if len(onsets) > 30 else "~ hh ~ hh"
    else:
        layer2 = " ".join(layer2_parts[:8])
    return f"{layer1}, {layer2}"


def _midi_to_strudel_note(midi: float) -> str | None:
    if not np.isfinite(midi) or midi < 24 or midi > 96:
        return None
    names = ["c", "cs", "d", "ds", "e", "f", "fs", "g", "gs", "a", "as", "b"]
    m = int(round(midi))
    octave = m // 12 - 1
    return f"{names[m % 12]}{octave}"


def _bass_one_bar(y: np.ndarray, sr: int, bpm: float) -> str:
    f0, voiced_flag, _ = librosa.pyin(y, fmin=41, fmax=180, sr=sr)
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4
    duration = len(y) / sr
    parts: list[str] = []
    for beat in range(4):
        t0 = beat * beat_sec
        if t0 >= duration:
            parts.append("~")
            continue
        i0 = int(t0 * sr)
        i1 = int(min(duration, t0 + beat_sec) * sr)
        seg_f0 = f0[i0:i1]
        seg_v = voiced_flag[i0:i1] if voiced_flag is not None else None
        if seg_f0 is None or seg_f0.size == 0:
            parts.append("~")
            continue
        mask = np.isfinite(seg_f0)
        if seg_v is not None:
            mask &= seg_v
        if not mask.any():
            parts.append("~")
            continue
        note = _midi_to_strudel_note(float(np.median(seg_f0[mask])))
        parts.append(note if note else "~")
    return " ".join(parts)


def analyze_symbolic(stem_dir: Path) -> SymbolicSketch:
    drums_path = stem_dir / "drums.wav"
    bass_path = stem_dir / "bass.wav"
    y_d, sr = librosa.load(drums_path, mono=True)
    duration_sec = float(len(y_d) / sr)

    tempo, _ = librosa.beat.beat_track(y=y_d, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])
    if not np.isfinite(bpm) or bpm < 60 or bpm > 200:
        bpm = 120.0

    onsets = librosa.onset.onset_detect(y=y_d, sr=sr, units="time", backtrack=True)
    drums = _drums_one_bar(y_d, sr, bpm, onsets)

    y_b, sr_b = librosa.load(bass_path, mono=True, sr=sr)
    bass = _bass_one_bar(y_b, sr_b, bpm)

    cpm = bpm / 4.0
    sec_per_cycle = 60.0 / cpm
    cycles = max(4, round(duration_sec / sec_per_cycle))

    return SymbolicSketch(
        bpm=round(bpm, 1),
        cycles=cycles,
        duration_sec=duration_sec,
        drums=drums,
        bass=bass,
        onset_count=int(onsets.size),
    )