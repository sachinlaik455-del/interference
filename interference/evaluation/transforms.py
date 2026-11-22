"""Robustness transforms: the documented ways perturbations get weakened in the wild.

Each transform mirrors a circumvention path reported in the literature (resize,
recompression, blur/denoise, noise+upscaling purification — Hoenig et al. arXiv:2406.12027).
"""
import io

import numpy as np
from PIL import Image, ImageFilter


def identity(im: Image.Image) -> Image.Image:
    return im.copy()


def resize_roundtrip(im: Image.Image, scale: float = 0.5) -> Image.Image:
    w, h = im.size
    down = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    return down.resize((w, h), Image.BICUBIC)


def jpeg_recompress(im: Image.Image, quality: int = 75) -> Image.Image:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def webp_recompress(im: Image.Image, quality: int = 75) -> Image.Image:
    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def gaussian_blur(im: Image.Image, radius: float = 1.0) -> Image.Image:
    return im.filter(ImageFilter.GaussianBlur(radius))


def median_denoise(im: Image.Image, size: int = 3) -> Image.Image:
    return im.filter(ImageFilter.MedianFilter(size))


def noisy_upscale(im: Image.Image, sigma: float = 0.1, scale: int = 2) -> Image.Image:
    """The strongest documented circumvention: Gaussian noise, then upscale.

    We use bicubic upscaling (no diffusion upscaler in the evaluation deployment;
    that difference is disclosed in the results).
    """
    arr = np.asarray(im, dtype=np.float32) / 255.0
    rng = np.random.default_rng(1234)
    arr = arr + rng.normal(0, sigma, arr.shape)
    noisy = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    w, h = noisy.size
    up = noisy.resize((w * scale, h * scale), Image.BICUBIC)
    return up.resize((w, h), Image.BICUBIC)


TRANSFORMS = {
    "identity": identity,
    "resize_50pct": resize_roundtrip,
    "jpeg_q75": jpeg_recompress,
    "webp_q75": webp_recompress,
    "blur_r1": gaussian_blur,
    "median_denoise": median_denoise,
    "noisy_upscale_2x": noisy_upscale,
}


# --- additional realistic social-media / handling transforms (audit v2) ---

def crop_10pct(im: Image.Image) -> Image.Image:
    """Center crop 10% off each side, then scale back to the original size."""
    w, h = im.size
    box = (int(w * 0.10), int(h * 0.10), int(w * 0.90), int(h * 0.90))
    return im.crop(box).resize((w, h), Image.LANCZOS)


def sharpen(im: Image.Image) -> Image.Image:
    return im.filter(ImageFilter.UnsharpMask(radius=2, percent=110, threshold=3))


def brightness_contrast(im: Image.Image) -> Image.Image:
    """A typical phone/social 'enhance' filter: lift brightness and contrast."""
    from PIL import ImageEnhance

    out = ImageEnhance.Brightness(im).enhance(1.15)
    return ImageEnhance.Contrast(out).enhance(1.10)


def metadata_strip(im: Image.Image) -> Image.Image:
    """Re-save through a fresh PNG encoder without any ancillary chunks.

    Image Card outputs are already metadata-free PNGs, so this measures whether
    mere re-encoding (which a platform does anyway) affects the perturbation.
    """
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return Image.open(buf).convert("RGB")


def social_media_feed(im: Image.Image) -> Image.Image:
    """Instagram-feed-like pipeline: resize to 1080 long side, JPEG q80."""
    w, h = im.size
    scale = min(1.0, 1080 / max(w, h))
    resized = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS) if scale < 1.0 else im.copy()
    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=80)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def crop_shift(im: Image.Image) -> Image.Image:
    """Off-center crop (cut the left 20%), keep the cropped frame."""
    w, h = im.size
    return im.crop((int(w * 0.20), 0, w, h))


TRANSFORMS_V2 = {
    **TRANSFORMS,
    "crop_10pct": crop_10pct,
    "sharpen": sharpen,
    "brightness_contrast": brightness_contrast,
    "metadata_strip": metadata_strip,
    "social_media_feed": social_media_feed,
    "crop_shift": crop_shift,
}
