"""Local finishing applied to exported images: upscaling, colour and sharpness. No API call, no new detail:
upscaling is high-quality resampling, not AI reconstruction."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from PIL import Image, ImageEnhance, ImageFilter

from .images import encode_png, load_image

SCALES = (1, 2, 4, 6)
MAX_LONG_SIDE = 12288


@dataclass(frozen=True)
class Finish:
    scale: int = 1
    brightness: int = 0  # percent, -50..50
    contrast: int = 0
    saturation: int = 0
    sharpen: int = 0  # 0..100

    @property
    def is_noop(self) -> bool:
        return self == Finish()

    def to_dict(self) -> dict:
        return asdict(self)


def apply_finish(data: bytes, f: Finish) -> bytes:
    """PNG bytes in, PNG bytes out; the input is returned untouched when there is nothing to do."""
    if f.is_noop:
        return data
    img = load_image(data, max_bytes=10**9, max_side=10**5)
    for value, enhancer in ((f.brightness, ImageEnhance.Brightness), (f.contrast, ImageEnhance.Contrast),
                            (f.saturation, ImageEnhance.Color)):
        if value:
            img = enhancer(img).enhance(1 + max(-50, min(50, value)) / 100)
    scale = min(max(1, f.scale), MAX_LONG_SIDE / max(img.size))
    if scale > 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    if f.sharpen:
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=max(0, min(100, f.sharpen)) * 2, threshold=2))
    return encode_png(img)
