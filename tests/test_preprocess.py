"""Engine preprocessing: signatures, EXIF, alpha, corruption, bounds."""
import io

import pytest
from PIL import Image

from interference.engine import InvalidImage, inspect_image, load_validated
from tests.conftest import make_jpeg, make_png

MAX_PIXELS = 36_000_000


def test_detects_real_format_ignoring_extension():
    png = make_png()
    meta = inspect_image(png, MAX_PIXELS)
    assert meta.format == "PNG"
    # JPEG bytes named .png must still be detected as JPEG.
    jpeg = make_jpeg()
    assert inspect_image(jpeg, MAX_PIXELS).format == "JPEG"


def test_rejects_non_image_bytes():
    with pytest.raises(InvalidImage) as e:
        inspect_image(b"#!/bin/sh\nrm -rf /\n" * 10, MAX_PIXELS)
    assert e.value.code == "unsupported_format"


def test_rejects_empty():
    with pytest.raises(InvalidImage) as e:
        inspect_image(b"", MAX_PIXELS)
    assert e.value.code == "empty_file"


def test_rejects_truncated_png():
    good = make_png()
    with pytest.raises(InvalidImage) as e:
        inspect_image(good[: len(good) // 3], MAX_PIXELS)
    assert e.value.code in ("corrupt_image", "unsupported_format")


def test_rejects_oversized_dimensions():
    # A valid PNG header claiming huge dimensions without the data still passes PIL open,
    # so test the pixel-count gate with a real small image but a tiny limit.
    with pytest.raises(InvalidImage) as e:
        inspect_image(make_png(64, 64), 100)
    assert e.value.code == "too_large"


def test_rejects_tiny():
    with pytest.raises(InvalidImage) as e:
        inspect_image(make_png(8, 8), MAX_PIXELS)
    assert e.value.code == "too_small"


def test_exif_orientation_applied():
    im = Image.new("RGB", (40, 20), (10, 200, 30))
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6  # rotate 90
    im.save(buf, format="JPEG", exif=exif)
    out, meta = load_validated(buf.getvalue(), MAX_PIXELS)
    assert meta.orientation == 6
    assert out.size == (20, 40)  # transposed


def test_alpha_flattened_onto_white():
    im = Image.new("RGBA", (20, 20), (255, 0, 0, 0))  # fully transparent red
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    out, meta = load_validated(buf.getvalue(), MAX_PIXELS)
    assert meta.had_alpha
    assert out.mode == "RGB"
    # transparent area composited on white
    assert out.getpixel((0, 0)) == (255, 255, 255)


def test_dimensions_preserved():
    im = make_png(37, 53)
    out, meta = load_validated(im, MAX_PIXELS)
    assert out.size == (37, 53)
