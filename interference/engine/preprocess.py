"""Image intake: signature validation, integrity, EXIF orientation, alpha, color profiles.

Raw bytes are the source of truth; filename extensions are never trusted.
"""
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageCms, ImageOps

# PNG and WebP signatures kept for completeness; JPEG has a 3-byte prefix.
_SIGNATURES = (
    (b"\xff\xd8\xff", "JPEG"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
)

_ALPHA_MODES = {"RGBA", "LA", "PA", "RGBa", "La"}


class InvalidImage(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ImageInspect:
    format: str
    width: int
    height: int
    had_alpha: bool
    has_icc: bool
    orientation: int
    mode: str


def _detect_format(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    raise InvalidImage("unsupported_format", "File is not a supported image (JPEG, PNG, or WebP).")


def inspect_image(data: bytes, max_pixels: int) -> ImageInspect:
    if len(data) == 0:
        raise InvalidImage("empty_file", "File is empty.")
    fmt = _detect_format(data)
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()  # structural integrity; rejects truncated/corrupt files
    except Image.DecompressionBombError:
        raise InvalidImage("too_large", "Image exceeds the maximum pixel count.")
    except Exception:
        raise InvalidImage("corrupt_image", "File is not a readable image.")

    try:
        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            mode = im.mode
            has_icc = bool(im.info.get("icc_profile"))
            orientation = 1
            try:
                exif = im.getexif()
                orientation = int(exif.get(274, 1) or 1)
            except Exception:
                orientation = 1
            had_alpha = im.mode in _ALPHA_MODES or (
                im.mode == "P" and "transparency" in im.info
            )
    except Exception:
        raise InvalidImage("corrupt_image", "File is not a readable image.")

    if width * height > max_pixels:
        raise InvalidImage("too_large", f"Image exceeds the maximum of {max_pixels} pixels.")
    if min(width, height) < 16:
        raise InvalidImage("too_small", "Image is smaller than 16x16 pixels.")

    return ImageInspect(
        format=fmt,
        width=width,
        height=height,
        had_alpha=had_alpha,
        has_icc=has_icc,
        orientation=orientation,
        mode=mode,
    )


def load_validated(data: bytes, max_pixels: int) -> tuple[Image.Image, ImageInspect]:
    """Return an RGB PIL image, EXIF-oriented, alpha flattened onto white, plus the inspect record."""
    meta = inspect_image(data, max_pixels)
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode in _ALPHA_MODES or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(background, rgba)
    meta = ImageInspect(
        format=meta.format,
        width=im.width,
        height=im.height,
        had_alpha=meta.had_alpha,
        has_icc=meta.has_icc,
        orientation=meta.orientation,
        mode=im.mode,
    )
    return im.convert("RGB"), meta


def icc_profile_bytes(data: bytes) -> bytes | None:
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.info.get("icc_profile")
    except Exception:
        return None


def to_unit_array(im: Image.Image) -> np.ndarray:
    """HWC uint8 array from an RGB image."""
    return np.asarray(im, dtype=np.uint8)


_ = ImageCms  # reserved: output-side ICC preservation happens in the worker save path
