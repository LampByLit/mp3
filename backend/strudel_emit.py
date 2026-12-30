"""Build Strudel source and strudel.json for demixed stems."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STEM_KEYS = ("drums", "bass", "other", "vocals")
SAMPLE_NAMES = {
    "drums": "drums_stem",
    "bass": "bass_stem",
    "other": "other_stem",
    "vocals": "vocals_stem",
}


def build_strudel_json(stems_dir: str = "stems/") -> dict[str, Any]:
    base = stems_dir if stems_dir.endswith("/") else f"{stems_dir}/"
    manifest: dict[str, Any] = {"_base": base}
    for key in STEM_KEYS:
        manifest[SAMPLE_NAMES[key]] = f"{key}.wav"
    return manifest


def build_copypasta_code(bpm: float = 120.0, title: str = "Imported track") -> str:
    """Portable Strudel: user sets BASE to a public URL of the zip's stems folder."""
    cpm = bpm / 4.0
    lines = [
        f"// @title {title}",
        f"// @tempo {int(bpm) if bpm == int(bpm) else bpm}",
        "// Host the stems/ folder from the download zip, then set BASE:",
        'const BASE = "https://REPLACE_WITH_YOUR_STEM_FOLDER_URL/";',
        "",
        f"setcpm({cpm});",
        "",
        "samples({",
    ]
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        lines.append(f'  {name}: "{key}.wav",')
    lines.append("}, BASE);")
    lines.append("")
    lines.append("// Demixed remake — tweak gains and swap symbolic patterns later")
    gains = {"drums": 0.9, "bass": 0.85, "vocals": 0.95, "other": 0.75}
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        g = gains[key]
        lines.append(f'$: s("{name}").gain({g})')
    lines.append("")
    return "\n".join(lines)


def build_player_code(sample_urls: dict[str, str], bpm: float = 120.0, title: str = "Imported track") -> str:
    """Strudel for in-browser playback with absolute sample URLs (e.g. blob:)."""
    cpm = bpm / 4.0
    lines = [
        f"// @title {title}",
        f"setcpm({cpm});",
        "",
        "samples({",
    ]
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        url = sample_urls.get(key, "")
        lines.append(f'  {name}: "{url}",')
    lines.append("});")
    lines.append("")
    gains = {"drums": 0.9, "bass": 0.85, "vocals": 0.95, "other": 0.75}
    for key in STEM_KEYS:
        name = SAMPLE_NAMES[key]
        g = gains[key]
        lines.append(f'$: s("{name}").gain({g})')
    lines.append("")
    return "\n".join(lines)


def write_bundle_files(out_dir: Path, bpm: float, title: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stems = out_dir / "stems"
    stems.mkdir(exist_ok=True)
    copy_path = out_dir / "song.strudel.js"
    copy_path.write_text(build_copypasta_code(bpm=bpm, title=title), encoding="utf-8")
    json_path = out_dir / "strudel.json"
    json_path.write_text(json.dumps(build_strudel_json("stems/"), indent=2), encoding="utf-8")
    return copy_path