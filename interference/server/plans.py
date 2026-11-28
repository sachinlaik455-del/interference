"""Plan catalog and entitlements — the single lookup point for every plan limit.

Future billing only flips `users.plan` (e.g., a payment-provider webhook); every quota,
batch cap, storage allowance and retention window is derived here, so no other code
changes when paid tiers launch. Paid plans are declared but not offered until billing
is implemented; their limits are placeholders that must be reviewed before enabling.
"""
from dataclasses import dataclass

from .config import settings


@dataclass(frozen=True)
class PlanLimits:
    name: str
    is_guest: bool
    max_batch_files: int
    storage_mb: int
    active_jobs: int
    uploads_per_day: int | None      # rolling 24 h cap (guest plans)
    monthly_jobs: int | None         # calendar-month cap (account plans)
    retention_hours: int | None      # guests: automatic purge window
    retention_days: int | None       # accounts: retention window


def _limits_for_plan(plan: str) -> PlanLimits:
    if plan == "guest":
        return PlanLimits(
            name="guest", is_guest=True,
            max_batch_files=settings.guest_max_files,
            storage_mb=settings.guest_storage_mb,
            active_jobs=settings.guest_active_jobs,
            uploads_per_day=settings.guest_uploads_per_day,
            monthly_jobs=None,
            retention_hours=settings.guest_retention_hours,
            retention_days=None,
        )
    if plan == "pro":
        # Placeholder for the future paid tier — not offered until billing exists.
        return PlanLimits(
            name="pro", is_guest=False,
            max_batch_files=settings.max_batch_files,
            storage_mb=settings.free_storage_mb,
            active_jobs=settings.max_active_jobs_per_user,
            uploads_per_day=None,
            monthly_jobs=settings.free_monthly_jobs,
            retention_hours=None,
            retention_days=settings.retention_days,
        )
    # "free" and any unknown plan value fall back to the free entitlements.
    return PlanLimits(
        name="free", is_guest=False,
        max_batch_files=settings.max_batch_files,
        storage_mb=settings.free_storage_mb,
        active_jobs=settings.max_active_jobs_per_user,
        uploads_per_day=None,
        monthly_jobs=settings.free_monthly_jobs,
        retention_hours=None,
        retention_days=settings.retention_days,
    )


def limits_for(user: dict) -> PlanLimits:
    return _limits_for_plan(user.get("plan") or "free")
