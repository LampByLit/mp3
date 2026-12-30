"""Prefab Strudel — RolandTR808 + chip synths, no sample URLs (works on strudel.cc)."""

from __future__ import annotations

from symbolic import SymbolicSketch


def emit_symbolic(sketch: SymbolicSketch, title: str) -> str:
    bpm = sketch.bpm
    cpm = bpm / 4.0
    cycles = sketch.cycles
    drums_esc = sketch.drums.replace('"', '\\"')
    bass_inner = sketch.bass.replace(" ", " ")

    return f"""// @title {title}
// @tempo {bpm}
// @length {cycles} cycles — symbolic sketch (808 + synth), not stem playback
// Paste at https://strudel.cc/ → evaluate → play

setcpm({cpm});

const drums = s("{drums_esc}")
  .bank("RolandTR808")
  .gain(0.82)
  .crush(10);

const bass = note("<{bass_inner}>")
  .s("sawtooth")
  .lpf(420)
  .gain(0.48)
  .crush(8);

const other = note("~")
  .s("triangle")
  .gain(0.22)
  .lpf(2000)
  .delay(0.2)
  .delaytime(0.375);

arrange([
  [{cycles}, stack(drums, bass, other)],
])
"""