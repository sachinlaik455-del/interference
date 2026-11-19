"""Quality metrics sanity."""
import numpy as np

from interference.engine.metrics import compute_quality_metrics, psnr


def test_identical_images():
    a = np.full((32, 32, 3), 100, dtype=np.uint8)
    m = compute_quality_metrics(a, a, lpips_fn=None)
    assert m["psnr"] is None  # identical images: infinite PSNR is not JSON-representable
    assert m["ssim"] == 1.0
    assert m["max_delta_8bit"] == 0
    assert m["changed_pixel_ratio"] == 0.0


def test_small_perturbation():
    a = np.full((32, 32, 3), 100, dtype=np.uint8)
    b = a.copy()
    b[0, 0, 0] += 10
    m = compute_quality_metrics(a, b, lpips_fn=None)
    assert m["max_delta_8bit"] == 10
    assert m["psnr"] > 30  # a single 10-level change on a flat image is high fidelity
    assert 0 < m["changed_pixel_ratio"] < 0.01


def test_psnr_known_value():
    a = np.zeros((10, 10, 3), dtype=np.uint8)
    b = np.full((10, 10, 3), 10, dtype=np.uint8)
    # mse = 100/255^2 -> psnr = 10*log10(255^2/100) ≈ 28.13
    assert abs(psnr(a, b) - 28.13) < 0.05
