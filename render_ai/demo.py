"""Synthetic 'bakery' line drawings (counter, red frame C01-C02, white wall A, two sinks) from 3 cameras.

These are fixtures for offline tests and the demo project. They are NOT real SketchUp exports; real
camera images are still required for the live pilot (see README).
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from .images import encode_png

W, H = 960, 640
# name: (detail code, (x0, y0, x1, y1) normalised in the front view, depth 0..1)
ELEMENTS = {
    "A": ("A", (0.05, 0.15, 0.95, 0.78), 0.0),
    "COUNTER": ("COUNTER", (0.15, 0.55, 0.60, 0.78), 0.5),
    "C01": ("C01", (0.65, 0.20, 0.69, 0.78), 0.6),
    "C02": ("C02", (0.85, 0.20, 0.89, 0.78), 0.6),
    "SINK1": ("SINK1", (0.20, 0.50, 0.30, 0.55), 0.5),
    "SINK2": ("SINK2", (0.40, 0.50, 0.50, 0.55), 0.5),
}
VIEWS = {  # camera shift of x per unit depth, elements not visible from that camera
    "front": {"shift": 0.0, "hidden": []},
    "left": {"shift": -0.14, "hidden": []},
    "right": {"shift": 0.14, "hidden": ["SINK2"]},
}
DETAIL_COLORS = {"A": "white wall", "COUNTER": "oak", "C01": "red steel", "C02": "red steel",
                 "SINK1": "stainless", "SINK2": "stainless"}


def _box(view: str, name: str) -> tuple[float, float, float, float]:
    _, (x0, y0, x1, y1), depth = ELEMENTS[name]
    s = VIEWS[view]["shift"] * (depth - 0.3)
    return x0 + s, y0, x1 + s, y1


def lineart_png(view: str) -> bytes:
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.line((0, 0.78 * H, W, 0.78 * H), fill="black", width=3)
    for name in ELEMENTS:
        if name in VIEWS[view]["hidden"]:
            continue
        x0, y0, x1, y1 = _box(view, name)
        d.rectangle((x0 * W, y0 * H, x1 * W, y1 * H), outline="black", width=3)
    return encode_png(img)


def landmarks(view: str) -> list[dict]:
    """Corner landmarks in original image pixels for everything visible from this camera."""
    out = []
    for name in ELEMENTS:
        if name in VIEWS[view]["hidden"]:
            continue
        x0, y0, x1, y1 = _box(view, name)
        for tag, (x, y) in {"tl": (x0, y0), "tr": (x1, y0), "bl": (x0, y1), "br": (x1, y1)}.items():
            out.append({"name": f"{name}.{tag}", "detail": name, "x": x * W, "y": y * H})
    return out


def regions(view: str) -> list[dict]:
    res = []
    for name, (code, _, _) in ELEMENTS.items():
        vis = "out" if name in VIEWS[view]["hidden"] else "clear"
        x0, y0, x1, y1 = _box(view, name)
        res.append({"code": code, "name": name.title(), "material": DETAIL_COLORS[name], "visibility": vis,
                    "box": (x0, y0, x1, y1), "shared": name in ("COUNTER", "C01", "C02", "A")})
    return res


def sample_png(color: tuple[int, int, int] = (150, 110, 70)) -> bytes:
    img = Image.new("RGB", (128, 128), color)
    d = ImageDraw.Draw(img)
    for y in range(0, 128, 16):
        d.line((0, y, 128, y), fill=tuple(max(0, c - 25) for c in color), width=2)
    return encode_png(img)
