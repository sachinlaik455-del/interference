"""Model loading and device management for the worker process.

The 6GB-class deployment only keeps one heavy model in VRAM at a time; the pipeline
(unet + text encoder) is loaded for diffusion attacks and evaluation, then unloaded.
"""
import gc
import threading
from dataclasses import dataclass

import torch
from diffusers import AutoencoderKL, StableDiffusionPipeline

from ..server.config import settings

_lock = threading.Lock()


@dataclass
class DeviceInfo:
    cuda_available: bool
    device: str
    vram_total_gb: float = 0.0
    vram_free_gb: float = 0.0


def device_info() -> DeviceInfo:
    if torch.cuda.is_available():
        free, total = torch.cuda.mem_get_info()
        return DeviceInfo(True, "cuda", total / 1e9, free / 1e9)
    if torch.backends.mps.is_available():
        return DeviceInfo(True, "mps")
    return DeviceInfo(False, "cpu")


class ModelRegistry:
    """Lazy model cache bound to one worker process."""

    def __init__(self) -> None:
        self._vae = None
        self._pipe = None
        self._lpips = None
        self.device = device_info().device
        self.model_id = settings.sd_model_id

    # -- encoder attack ----------------------------------------------------
    def vae(self) -> AutoencoderKL:
        with _lock:
            if self._vae is None:
                vae = AutoencoderKL.from_pretrained(self.model_id, subfolder="vae", variant="fp16")
                dtype = torch.float16 if self.device == "cuda" else torch.float32
                self._vae = vae.to(self.device, dtype=dtype).eval()
                for p in self._vae.parameters():
                    p.requires_grad_(False)
            return self._vae

    # -- evaluation / diffusion attack -------------------------------------
    def pipeline(self) -> StableDiffusionPipeline:
        with _lock:
            if self._pipe is None:
                pipe = StableDiffusionPipeline.from_pretrained(self.model_id, variant="fp16")
                dtype = torch.float16 if self.device == "cuda" else torch.float32
                self._pipe = pipe.to(self.device, dtype=dtype)
                self._pipe.set_progress_bar_config(disable=True)
            return self._pipe

    def unload_pipeline(self) -> None:
        with _lock:
            if self._pipe is not None:
                del self._pipe
                self._pipe = None
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

    def lpips_fn(self):
        with _lock:
            if self._lpips is None:
                from torchmetrics.image import LearnedPerceptualImagePatchSimilarity

                self._lpips = LearnedPerceptualImagePatchSimilarity(net_type="vgg").to(self.device)
            return self._lpips

    def cuda_ok(self) -> bool:
        return torch.cuda.is_available()


registry = ModelRegistry()
