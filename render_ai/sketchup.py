"""SketchUp bridge: read an export written by the Render AI SketchUp extension and package that extension.

An export is a folder with ``manifest.json`` and one line-art image per scene (see sketchup_ext/).
"""
from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ImageError
from .images import atomic_write

FORMAT = "renderai-sketchup"
VERSION = 1
EXTENSION_DIR = Path(__file__).resolve().parent / "sketchup_ext"
RBZ_NAME = "RenderAI-SketchUp.rbz"


@dataclass(frozen=True)
class Scene:
    name: str
    data: bytes
    camera: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Export:
    model: str
    scenes: list[Scene]


def load_export(manifest: Path, *, max_bytes: int = 20 * 1024 * 1024) -> Export:
    manifest = Path(manifest)
    try:
        m = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if m.get("format") != FORMAT or m.get("version") != VERSION:
            raise ImageError("Not a Render AI SketchUp export.")
        scenes, seen = [], set()
        for s in m["scenes"]:
            name, file = str(s["name"]).strip(), str(s["file"])
            if not name or name in seen:
                raise ImageError(f"SketchUp export has an empty or repeated scene name: '{name}'.")
            seen.add(name)
            if "/" in file or "\\" in file or file in ("", ".", ".."):  # only files next to the manifest
                raise ImageError("Not a Render AI SketchUp export.")
            path = manifest.parent / file
            if not path.is_file():
                raise ImageError(f"SketchUp export is missing the image '{file}'.")
            if path.stat().st_size > max_bytes:
                raise ImageError(f"SketchUp export image '{file}' is too large.")
            scenes.append(Scene(name, path.read_bytes(), dict(s.get("camera") or {})))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ImageError("Not a Render AI SketchUp export.") from exc
    if not scenes:
        raise ImageError("SketchUp export has no scenes.")
    return Export(str(m.get("model") or "model"), scenes)


def latest_export(inbox: Path) -> Path | None:
    """manifest.json of the newest complete export (folders still being written end in .tmp)."""
    found = [p for p in Path(inbox).glob("*/manifest.json") if not p.parent.name.endswith(".tmp")]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def build_rbz(dest: Path) -> Path:
    """Zip the extension into the .rbz that SketchUp's Extension Manager installs."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(EXTENSION_DIR.rglob("*.rb")):
            z.write(f, f.relative_to(EXTENSION_DIR).as_posix())
    atomic_write(Path(dest), buf.getvalue())
    return Path(dest)


if __name__ == "__main__":  # python -m render_ai.sketchup dist/RenderAI-SketchUp.rbz
    import sys
    print(build_rbz(Path(sys.argv[1] if len(sys.argv) > 1 else RBZ_NAME)))
