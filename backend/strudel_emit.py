"""Build Strudel source and strudel.json for demixed stems."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

STEM_KEYS = ("drums", "bass", "other", "vocals")
SAMPLE_NAMES = {
    "drums": "drums_stem",
    "bass": "bass_stem",
    "other": "other_stem",
    "vocals": "vocals_stem",
}
GAINS = {"drums": 0.9, "bass": 0.85, "vocals": 0.95, "other": 0.75}


def wav_duration_sec(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def cycles_for_duration(duration_sec: float, bpm: float) -> int:
    """Strudel cycles so loopAt(cycles) spans the full stem (setcpm = bpm/4)."""
    cpm = bpm / 4.0
    sec_per_cycle = 60.0 / cpm
    return max(1, round(duration_sec / sec_per_cycle))


def _stack_pattern(cycles: int) -> list[str]:
    lines = ["$: stack("]
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        g = GAINS[key]
        lines.append(f'  s("{name}").loopAt({cycles}).gain({g}),')
    lines.append(")")
    return lines


def build_strudel_json(stems_dir: str = "stems/") -> dict[str, Any]:
    base = stems_dir if str(stems_dir).endswith("/") else f"{stems_dir}/"
    manifest: dict[str, Any] = {"_base": base}
    for key in STEM_KEYS:
        manifest[SAMPLE_NAMES[key]] = f"{key}.wav"
    return manifest


def build_copypasta_code(
    bpm: float = 120.0,
    title: str = "Imported track",
    cycles: int = 32,
    duration_sec: float = 0.0,
    hosted_urls: dict[str, str] | None = None,
    samples_manifest_url: str | None = None,
) -> str:
    """Strudel for strudel.cc — prefer samples_manifest_url (strudel.json on our host)."""
    cpm = bpm / 4.0
    dur_note = f"{duration_sec:.1f}s" if duration_sec else "full track"
    lines = [
        f"// @title {title}",
        f"// @tempo {int(bpm) if bpm == int(bpm) else bpm}",
        f"// @length {cycles} cycles (~{dur_note} at default BPM)",
        "// Demixed stems (your song). In strudel.cc: evaluate, then press play.",
    ]
    if samples_manifest_url:
        lines.append("// Stems URL valid ~1 hour on this app.")
    lines.extend(["", f"setcpm({cpm});", ""])
    if samples_manifest_url:
        url = samples_manifest_url.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'await samples("{url}");')
    elif hosted_urls:
        lines.extend(["await samples({"])
        for key in STEM_KEYS:
            name = SAMPLE_NAMES[key]
            url = hosted_urls[key].replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'  {name}: "{url}",')
        lines.append("});")
    else:
        lines.append('await samples("PASTE_STRUDEL_JSON_URL");')
    lines.append("")
    lines.extend(_stack_pattern(cycles))
    lines.append("")
    return "\n".join(lines)


def build_player_code(
    sample_urls: dict[str, str],
    bpm: float = 120.0,
    title: str = "Imported track",
    cycles: int = 32,
) -> str:
    """In-browser playback with full URLs (blob: or https:)."""
    cpm = bpm / 4.0
    lines = [
        f"// @title {title}",
        f"setcpm({cpm});",
        "",
        "await samples({",
    ]
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        url = sample_urls.get(key, "").replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  {name}: "{url}",')
    lines.append("});")
    lines.append("")
    lines.extend(_stack_pattern(cycles))
    lines.append("")
    return "\n".join(lines)


def write_bundle_files(
    out_dir: Path,
    bpm: float,
    title: str,
    cycles: int,
    duration_sec: float,
    hosted_urls: dict[str, str] | None = None,
    samples_manifest_url: str | None = None,
    symbolic_code: str | None = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stems = out_dir / "stems"
    stems.mkdir(exist_ok=True)
    copy_path = out_dir / "song.strudel.js"
    if symbolic_code:
        copy_path.write_text(symbolic_code, encoding="utf-8")
    else:
        copy_path.write_text(
            build_copypasta_code(
                bpm=bpm,
                title=title,
                cycles=cycles,
                duration_sec=duration_sec,
                hosted_urls=hosted_urls,
                samples_manifest_url=samples_manifest_url,
            ),
            encoding="utf-8",
        )
    json_path = out_dir / "strudel.json"
    json_path.write_text(json.dumps(build_strudel_json("stems/"), indent=2), encoding="utf-8")
    return copy_path