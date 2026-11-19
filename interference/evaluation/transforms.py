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
