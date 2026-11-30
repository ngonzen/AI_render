import io

import pytest
from PIL import Image

from render_ai import demo
from render_ai.errors import ImageError
from render_ai.images import (FrameTransform, atomic_write, crop_region, encode_png, lineart_overlay, load_image,
                              pad_to_canvas, sniff_format, validate_result_image)


def test_format_detected_from_bytes_not_name():
    assert sniff_format(demo.lineart_png("front")) == "png"
    with pytest.raises(ImageError):
        sniff_format(b"GIF89a....")


def test_corrupt_truncated_and_empty_rejected():
    data = demo.lineart_png("front")
    with pytest.raises(ImageError):
        load_image(data[: len(data) // 2])
    with pytest.raises(ImageError):
        load_image(b"")
    with pytest.raises(ImageError):
        load_image(b"\x89PNG\r\n\x1a\n" + b"junk" * 10)


def test_size_limits():
    data = demo.lineart_png("front")
    with pytest.raises(ImageError):
        load_image(data, max_bytes=100)
    with pytest.raises(ImageError):
        load_image(data, max_side=100)


def test_exif_orientation_applied_and_ratio_kept():
    img = Image.new("RGB", (200, 100), "white")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW when displayed
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    out = load_image(buf.getvalue())
    assert out.size == (100, 200)


def test_padding_roundtrip_restores_exact_frame():
    img = load_image(demo.lineart_png("left"))
    padded, tf = pad_to_canvas(img, 1024, 1024)
    assert padded.size == (1024, 1024)
    back = tf.restore(padded)
    assert back.size == img.size
    assert FrameTransform.from_dict(tf.to_dict()) == tf
    x, y = tf.to_canvas_point(100, 50)
    ox, oy = tf.to_original_point(x, y)
    assert (round(ox), round(oy)) == (100, 50)


def test_restore_rejects_wrong_aspect():
    img = load_image(demo.lineart_png("left"))
    _, tf = pad_to_canvas(img, 1024, 1024)
    with pytest.raises(ImageError):
        tf.restore(Image.new("RGB", (1000, 500)))


def test_crop_and_overlay():
    img = load_image(demo.lineart_png("front"))
    assert crop_region(img, (0.1, 0.1, 0.3, 0.3)).size[0] > 100
    with pytest.raises(ImageError):
        crop_region(img, (0.5, 0.5, 0.5, 0.5))
    assert lineart_overlay(Image.new("RGB", img.size, "green"), img).size == img.size


def test_atomic_write_leaves_no_partial_file(tmp_path, monkeypatch):
    p = tmp_path / "x" / "a.png"
    atomic_write(p, b"abc")
    assert p.read_bytes() == b"abc"
    import os

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(tmp_path / "x" / "b.png", b"zzz")
    assert [f.name for f in (tmp_path / "x").iterdir()] == ["a.png"]


def test_validate_result_rejects_text_and_truncated():
    with pytest.raises(ImageError):
        validate_result_image(b"I cannot draw that.")
    data = encode_png(Image.new("RGB", (64, 64), "red"))
    with pytest.raises(ImageError):
        validate_result_image(data[:40])
    assert validate_result_image(data).size == (64, 64)
