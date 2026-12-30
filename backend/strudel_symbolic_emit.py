"""Prefab Strudel — RolandTR808 + chip synths, no sample URLs (works on strudel.cc)."""

from __future__ import annotations

from symbolic import SymbolicSketch


def emit_symbolic(sketch: SymbolicSketch, title: str) -> str:
    bpm = sketch.bpm
    cpm = round(bpm / 4.0, 3)
    cycles = sketch.cycles
    drums_esc = sketch.drums.replace('"', '\\"')
    bass_tokens = sketch.bass.split()

    return f"""// @title {title}
// @tempo {bpm}
// @length {cycles} cycles — symbolic sketch (808 + synth), not stem playback
// Paste at https://strudel.cc/ → evaluate → play

setcpm({cpm});

const drums = s("{drums_esc}")
  .bank("RolandTR808")
  .gain(0.82)
  .crush(10);

const bass = note("<{' '.join(bass_tokens)}>")
  .s("sawtooth")
  .lpf(420)
  .gain(0.48)
  .crush(8);

const other = n("0 2 4 7")
  .scale("c4:minor")
  .s("triangle")
  .gain(0.12)
  .lpf(2000)
  .slow(4);

arrange(
  [{cycles}, stack(drums, bass, other)],
);
"""