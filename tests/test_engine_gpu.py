"""Real engine tests — require CUDA + the SD model in the local HF cache.

Run explicitly: pytest tests/test_engine_gpu.py -m gpu
These exercise the actual PhotoGuard-method attack, not a stub.
"""
import numpy as np
import pytest

from tests.conftest import make_png

pytestmark = pytest.mark.gpu


@pytest.fixture(scope="module")
def torch_env():
    import torch

    if not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    from interference.engine.models import registry

    return registry


def test_encoder_attack_bounds_and_imperceptibility(torch_env):
    """The perturbation must be real, bounded, and visually imperceptible by the numbers."""
    from PIL import Image

    from interference.engine.encoder_attack import protect_image
    from interference.engine.profiles import PROFILES

    im = Image.open(__import__("io").BytesIO(make_png(256, 192))).convert("RGB")
    # Add photographic variation so the attack has structure to work with.
    rng = np.random.default_rng(7)
    arr = (np.asarray(im, dtype=np.int32) + rng.integers(-20, 20, (192, 256, 3))).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(arr)

    progress_seen = []
    out, stats = protect_image(
        im, torch_env.vae(), PROFILES["balanced"], seed=1234,
        device=torch_env.device, progress_cb=progress_seen.append,
    )
    assert out.size == im.size  # dimensions preserved exactly
    assert progress_seen and abs(progress_seen[-1] - 1.0) < 1e-6  # real progress reported

    a = np.asarray(im, dtype=np.int16)
    b = np.asarray(out, dtype=np.int16)
    delta = b - a
    # Bound: profile eps 0.06 in [-1,1] space = 7.65 levels at 8 bits.
    assert np.abs(delta).max() <= 8, f"max delta {np.abs(delta).max()} exceeds bound"
    assert np.abs(delta).mean() > 0, "perturbation must actually change pixels"
    assert stats["final_loss"] == stats["final_loss"]  # finite (not NaN)


def test_encoder_attack_deterministic_with_seed(torch_env):
    from io import BytesIO

    from PIL import Image

    from interference.engine.encoder_attack import protect_image
    from interference.engine.profiles import PROFILES

    im = Image.open(BytesIO(make_png(128, 128)))
    profile = PROFILES["balanced"]
    out1, _ = protect_image(im, torch_env.vae(), profile, seed=777, device=torch_env.device)
    out2, _ = protect_image(im, torch_env.vae(), profile, seed=777, device=torch_env.device)
    assert np.asarray(out1).tobytes() == np.asarray(out2).tobytes()


def test_encoder_attack_reduces_latent_norm(torch_env):
    """The optimization objective must actually move: latent norm decreases vs the original."""
    from io import BytesIO

    import torch
    from PIL import Image

    from interference.engine.encoder_attack import protect_image
    from interference.engine.profiles import PROFILES

    im = Image.open(BytesIO(make_png(128, 128)))
    profile = PROFILES["balanced"]

    def latent_norm(img):
        x = torch.from_numpy(np.asarray(img, dtype=np.float32) / 127.5 - 1.0)
        x = x.permute(2, 0, 1).unsqueeze(0).to(torch_env.device, dtype=torch.float16)
        with torch.no_grad(), torch.autocast("cuda"):
            return float(torch_env.vae().encode(x).latent_dist.mean.norm())

    n_orig = latent_norm(im)
    out, _ = protect_image(im, torch_env.vae(), profile, seed=5, device=torch_env.device)
    n_prot = latent_norm(out)
    assert n_prot < n_orig, f"latent norm did not decrease: {n_orig} -> {n_prot}"
