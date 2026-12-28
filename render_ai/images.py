"""Image reading, normalisation, frame transforms, crops, overlays and PNG output."""
from __future__ import annotations

import io
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

from .errors import ImageError

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
Image.MAX_IMAGE_PIXELS = 80_000_000


def sniff_format(data: bytes) -> str:
    """Detect the format from bytes only (file extensions are never trusted)."""
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    raise ImageError("Only PNG and JPEG images are supported (format detected from bytes).")


def load_image(data: bytes, *, max_bytes: int = 20 * 1024 * 1024, max_side: int = 4096) -> Image.Image:
    """Decode, fully verify, apply EXIF orientation and return RGB. Aspect ratio is preserved."""
    if not data:
        raise ImageError("Empty image.")
    if len(data) > max_bytes:
        raise ImageError(f"Image is {len(data) / 1e6:.1f} MB, over the {max_bytes / 1e6:.0f} MB limit.")
    sniff_format(data)
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError(f"Corrupt or unreadable image: {exc}") from exc
    img = ImageOps.exif_transpose(img)
    if max(img.size) > max_side:
        raise ImageError(f"Image side {max(img.size)} px is over the {max_side} px limit.")
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return img.convert("RGB")


def encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def validate_result_image(data: bytes, *, min_side: int = 16) -> Image.Image:
    """A provider result counts only if it is a real, decodable image."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ImageError("Provider returned no image bytes.")
    img = load_image(bytes(data), max_bytes=200 * 1024 * 1024, max_side=16384)
    if min(img.size) < min_side:
        raise ImageError(f"Provider image too small: {img.size}.")
    return img


def atomic_write(path: Path, data: bytes) -> None:
    """Write to a temp file in the same directory, fsync, then rename into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


@dataclass(frozen=True)
class FrameTransform:
    """Records how an export frame was placed on a standard canvas so it can be undone."""

    orig_w: int
    orig_h: int
    canvas_w: int
    canvas_h: int
    scale: float
    off_x: int
    off_y: int

    @property
    def scaled_w(self) -> int:
        return max(1, round(self.orig_w * self.scale))

    @property
    def scaled_h(self) -> int:
        return max(1, round(self.orig_h * self.scale))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "FrameTransform":
        return cls(**d)

    def apply(self, img: Image.Image, fill=(255, 255, 255)) -> Image.Image:
        if img.size != (self.orig_w, self.orig_h):
            raise ImageError(f"Expected {(self.orig_w, self.orig_h)}, got {img.size}.")
        canvas = Image.new("RGB", (self.canvas_w, self.canvas_h), fill)
        scaled = img if self.scale == 1 else img.resize((self.scaled_w, self.scaled_h), Image.LANCZOS)
        canvas.paste(scaled, (self.off_x, self.off_y))
        return canvas

    def restore(self, img: Image.Image) -> Image.Image:
        """Undo padding and scale using only the known transform (no guessing)."""
        if img.size != (self.canvas_w, self.canvas_h):
            # Providers may return a different resolution with the same canvas aspect: rescale first.
            ratio_c = self.canvas_w / self.canvas_h
            ratio_i = img.size[0] / img.size[1]
            if abs(ratio_c - ratio_i) > 0.01:
                raise ImageError(f"Result aspect {ratio_i:.3f} does not match canvas aspect {ratio_c:.3f}.")
            img = img.resize((self.canvas_w, self.canvas_h), Image.LANCZOS)
        box = (self.off_x, self.off_y, self.off_x + self.scaled_w, self.off_y + self.scaled_h)
        out = img.crop(box)
        if out.size != (self.orig_w, self.orig_h):
            out = out.resize((self.orig_w, self.orig_h), Image.LANCZOS)
        return out

    def to_canvas_point(self, x: float, y: float) -> tuple[float, float]:
        return x * self.scale + self.off_x, y * self.scale + self.off_y

    def to_original_point(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.off_x) / self.scale, (y - self.off_y) / self.scale


def pad_to_canvas(img: Image.Image, canvas_w: int, canvas_h: int) -> tuple[Image.Image, FrameTransform]:
    """Fit img inside a canvas without distortion (uniform scale + centred padding)."""
    w, h = img.size
    scale = min(canvas_w / w, canvas_h / h)
    sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
    tf = FrameTransform(w, h, canvas_w, canvas_h, scale, (canvas_w - sw) // 2, (canvas_h - sh) // 2)
    return tf.apply(img), tf


def crop_region(img: Image.Image, box: tuple[float, float, float, float], *, normalized: bool = True,
                margin: float = 0.0) -> Image.Image:
    """Crop a material sample. Box is (x0, y0, x1, y1), normalised 0..1 or pixels."""
    w, h = img.size
    x0, y0, x1, y1 = box
    if normalized:
        x0, x1, y0, y1 = x0 * w, x1 * w, y0 * h, y1 * h
    mx, my = (x1 - x0) * margin, (y1 - y0) * margin
    x0, y0, x1, y1 = max(0, x0 - mx), max(0, y0 - my), min(w, x1 + mx), min(h, y1 + my)
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise ImageError("Crop region is empty or outside the frame.")
    return img.crop((round(x0), round(y0), round(x1), round(y1)))


def paste_region(base: Image.Image, changed: Image.Image, box: tuple[float, float, float, float],
                 *, feather: float = 0.01) -> Image.Image:
    """`base` with only the normalised box taken from `changed`, edges blended."""
    w, h = base.size
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    soft = max(1, round(feather * max(w, h)))
    mask = Image.new("L", base.size, 0)
    ImageDraw.Draw(mask).rectangle((x0 - soft, y0 - soft, x1 + soft, y1 + soft), fill=255)
    return Image.composite(changed.convert("RGB"), base.convert("RGB"), mask.filter(ImageFilter.GaussianBlur(soft / 2)))


def lineart_overlay(render: Image.Image, lineart: Image.Image, opacity: float = 0.55,
                    color=(255, 0, 60)) -> Image.Image:
    """Semi-transparent original line layer over a render to check the camera."""
    if render.size != lineart.size:
        lineart = lineart.resize(render.size, Image.LANCZOS)
    dark = ImageOps.invert(lineart.convert("L"))
    mask = dark.point(lambda v: 0 if v < 40 else int(min(255, v) * opacity))
    tint = Image.new("RGB", render.size, color)
    return Image.composite(tint, render.convert("RGB"), mask)


def image_diff_score(a: Image.Image, b: Image.Image) -> float:
    """Mean absolute pixel difference, 0..255 (used by stub tests and the pilot report)."""
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a.convert("L"), b.convert("L"))
    hist = diff.histogram()
    return sum(i * c for i, c in enumerate(hist)) / max(1, a.size[0] * a.size[1])
