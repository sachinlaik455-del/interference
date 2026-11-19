"""Image-protection engine.

Reimplements the PhotoGuard encoder attack (Salman et al., arXiv:2302.06588) from the
published methodology and the reference implementation (MadryLab/photoguard, MIT,
commit 686bea75c786cb46c88fc396a0cd0ee3d7d28c2e). Independently engineered for
production; see docs/protection-method.md for the exact deltas.
"""
ALGORITHM_VERSION = "1.0.0"

from .encoder_attack import protect_image
from .preprocess import InvalidImage, inspect_image, load_validated

__all__ = [
    "ALGORITHM_VERSION",
    "InvalidImage",
    "inspect_image",
    "load_validated",
    "protect_image",
]
