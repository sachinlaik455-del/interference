"""Protection profiles. Each profile maps to concrete engine parameters — no decorative sliders.

Tradeoffs are real: iteration count drives optimization time and final latent distance;
epsilon is the L-inf pixel bound (in [-1,1] space) and drives both imperceptibility and
survival of quantization.
"""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ProfileConfig:
    method: str
    label: str
    description: str
    eps: float              # L-inf bound in [-1,1] pixel space
    iters: int              # PGD iterations
    step_size: float        # initial PGD step (decays to step_size/100)
    attack_res: int         # longest side used for optimization; perturbation is upsampled


# Default reference parameters from the PhotoGuard demo (eps=0.06, step=0.02, iters=1000).
PROFILES: dict[str, ProfileConfig] = {
    "balanced": ProfileConfig(
        method="encoder_attack",
        label="Balanced",
        description="Shorter optimization at the reference perturbation bound. Fastest; "
        "the weakest of the three profiles under sustained editing attempts.",
        eps=0.06,
        iters=250,
        step_size=0.02,
        attack_res=512,
    ),
    "strong": ProfileConfig(
        method="encoder_attack",
        label="Strong",
        description="The reference PhotoGuard demo configuration (1000 optimization steps). "
        "Slower, with more fully optimized perturbations.",
        eps=0.06,
        iters=1000,
        step_size=0.02,
        attack_res=512,
    ),
    "research": ProfileConfig(
        method="encoder_attack",
        label="Research",
        description="Experimental: a larger perturbation bound (more of the image's pixel range "
        "may change) and longer optimization. Can be faintly visible in flat areas.",
        eps=0.10,
        iters=2000,
        step_size=0.02,
        attack_res=768,
    ),
}

DIFFUSION_PROFILE = ProfileConfig(
    method="diffusion_attack",
    label="Diffusion (experimental)",
    description="Optimizes through the full diffusion UNet (PhotoGuard's diffusion attack). "
    "Requires a large-GPU deployment; unavailable on small-VRAM servers.",
    eps=0.05,
    iters=120,
    step_size=0.01,
    attack_res=512,
)


def get_profile(name: str) -> ProfileConfig:
    try:
        return PROFILES[name]
    except KeyError:
        raise KeyError(f"unknown profile: {name}") from None


def public_profiles() -> list[dict]:
    out = []
    for name, p in PROFILES.items():
        d = asdict(p)
        d["name"] = name
        d["max_delta_8bit"] = round(p.eps * 127.5)  # worst-case 8-bit levels per channel
        out.append(d)
    return out
