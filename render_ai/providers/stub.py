"""Deterministic offline providers. They prove the software flow, NOT image quality.

The render/post stubs keep the line art geometry (they only recolour flat areas), so geometry checks
on stub output are expected to pass. Failures can be injected per call for error-path tests.
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from ..images import encode_png, load_image
from .base import ImageInput, Providers, validate_direction


def _color(seed: str, shift: int = 0) -> tuple[int, int, int]:
    h = hashlib.sha256(seed.encode()).digest()
    return ((h[0] + shift) % 200 + 40, (h[1] + shift) % 200 + 40, (h[2] + shift) % 200 + 40)


@dataclass
class CallLog:
    calls: list[dict] = field(default_factory=list)
    fail_next: list[BaseException] = field(default_factory=list)  # popped, raised on the next call
    corrupt_next: int = 0
    text_only_next: int = 0

    def record(self, kind: str, prompt: str, images: list[ImageInput]) -> None:
        self.calls.append({"kind": kind, "prompt": prompt, "roles": [i.role for i in images],
                           "names": [i.name for i in images]})
        if self.fail_next:
            raise self.fail_next.pop(0)


class StubText:
    def __init__(self, log: CallLog | None = None):
        self.log = log or CallLog()

    def propose_directions(self, brief: dict, refs: list[ImageInput], n: int = 3) -> list[dict]:
        self.log.record("text", str(brief), refs)
        styles = ["warm timber", "industrial brick", "light minimal"]
        out = []
        for i in range(n):
            s = styles[i % len(styles)]
            out.append(validate_direction({
                "name": f"Hướng {i + 1}: {s}", "intent": f"{s} concept for {brief.get('building_type', 'project')}",
                "palette": [f"#{_color(s, k)[0]:02x}{_color(s, k)[1]:02x}{_color(s, k)[2]:02x}" for k in range(3)],
                "materials": [{"location": "quầy", "material": s}], "surfaces": ["matte"],
                "lighting": brief.get("lighting", "soft daylight"), "assumptions": ["stub"],
                "open_questions": ["stub question"],
            }))
        return out


class StubImage:
    """Serves as concept and render provider."""

    def __init__(self, log: CallLog | None = None, label: str = "img"):
        self.log, self.label = log or CallLog(), label

    def _finish(self, img: Image.Image) -> bytes:
        if self.log.text_only_next:
            self.log.text_only_next -= 1
            return b"Sorry, I can only reply with text."
        data = encode_png(img)
        if self.log.corrupt_next:
            self.log.corrupt_next -= 1
            return data[: len(data) // 2]
        return data

    def generate(self, prompt: str, size: str = "auto") -> bytes:
        self.log.record(f"{self.label}.generate", prompt, [])
        img = Image.new("RGB", (512, 384), _color(prompt))
        ImageDraw.Draw(img).rectangle((40, 40, 470, 340), outline=(255, 255, 255), width=4)
        return self._finish(img)

    def edit(self, prompt: str, images: list[ImageInput], size: str = "auto") -> bytes:
        self.log.record(f"{self.label}.edit", prompt, images)
        base = load_image(images[0].data)  # first image is always the geometry source
        # the tint follows the concept image (2nd input), so every view of one concept agrees on colour
        seed = hashlib.sha256(images[1].data).hexdigest() if len(images) > 1 else prompt
        tint = _color(seed)
        arr = np.asarray(base, dtype=np.int32)
        light = arr.sum(axis=2) >= 600  # keep dark lines, fill light areas
        res = arr.copy()
        res[light] = tint
        return self._finish(Image.fromarray(res.astype("uint8"), "RGB"))


class StubPost:
    def __init__(self, log: CallLog | None = None):
        self.log = log or CallLog()

    def edit(self, prompt: str, images: list[ImageInput]) -> bytes:
        self.log.record("post.edit", prompt, images)
        base = load_image(images[0].data)
        light_line = next((ln for ln in prompt.splitlines() if "Lighting group settings" in ln), prompt)
        warm = Image.new("RGB", base.size, _color(light_line, 90))  # same group settings -> same grade
        out = Image.blend(base, warm, 0.12)
        if self.log.text_only_next:
            self.log.text_only_next -= 1
            return b"text only"
        data = encode_png(out)
        if self.log.corrupt_next:
            self.log.corrupt_next -= 1
            return data[:50]
        return data


def build_stub_providers(log: CallLog | None = None) -> Providers:
    log = log or CallLog()
    return Providers(StubText(log), StubImage(log, "concept"), StubImage(log, "render"), StubPost(log), live=False)
