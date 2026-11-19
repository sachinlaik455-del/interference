"""Visual-quality metrics. These measure fidelity, NOT protection effectiveness."""
import numpy as np
import torch
import torch.nn.functional as F


def _to_u1(t: np.ndarray) -> torch.Tensor:
    x = torch.from_numpy(t.astype(np.float32) / 255.0)
    return x.permute(2, 0, 1).unsqueeze(0)


def psnr(original: np.ndarray, protected: np.ndarray) -> float | None:
    """Returns None for identical images (mathematically infinite; JSON has no Infinity)."""
    mse = np.mean((original.astype(np.float64) - protected.astype(np.float64)) ** 2) / (255.0**2)
    if mse == 0:
        return None
    return round(10.0 * float(np.log10(1.0 / mse)), 2)


def compute_quality_metrics(
    original_u8: np.ndarray,
    protected_u8: np.ndarray,
    lpips_fn=None,
    device: str = "cpu",
) -> dict:
    a, b = _to_u1(original_u8).to(device), _to_u1(protected_u8).to(device)
    metrics: dict = {"psnr": psnr(original_u8, protected_u8)}

    from torchmetrics.image import StructuralSimilarityIndexMeasure

    ssim = StructuralSimilarityIndexMeasure(data_range=1.0).to(device)
    metrics["ssim"] = round(float(ssim(a, b)), 4)

    if lpips_fn is not None:
        with torch.no_grad():
            value = float(lpips_fn(a * 2 - 1, b * 2 - 1))
        metrics["lpips"] = round(value, 4)
    else:
        metrics["lpips"] = None

    delta = np.abs(protected_u8.astype(np.int16) - original_u8.astype(np.int16))
    metrics["max_delta_8bit"] = int(delta.max())
    metrics["mean_delta_8bit"] = round(float(delta.mean()), 4)
    metrics["changed_pixel_ratio"] = round(float((delta > 0).mean()), 6)
    return metrics


def perceptual_distance(u8_a: np.ndarray, u8_b: np.ndarray, lpips_fn, device: str = "cpu") -> float:
    """LPIPS between two images; used by the evaluation subsystem for edit divergence."""
    a = _to_u1(u8_a).to(device) * 2 - 1
    b = _to_u1(u8_b).to(device) * 2 - 1
    with torch.no_grad():
        return round(float(lpips_fn(a, b)), 4)


_ = F  # keep import surface stable for tests that patch F.interpolate
