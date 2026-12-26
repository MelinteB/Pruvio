"""Only new Core registrations are gated. Never expose invite addresses."""
import os
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Enrollment:
    mode: str
    limit: int = 0
    invitations: frozenset = field(default_factory=frozenset, repr=False)

    def report(self):
        return dict(mode=self.mode, limit=self.limit, invited=len(self.invitations))


def enrollment():
    hosted = bool(os.getenv("RENDER_SERVICE_ID")) or os.getenv("APP_ENV","").lower() in ("production","staging") or any(
        os.getenv(flag, "").strip().lower() == "true" for flag in (
            "PRUVS_PLATFORM_COMBINED_STAGING", "PRUVS_PLATFORM_COMBINED_PRODUCTION"))
    mode = os.getenv("PRUVS_BETA_MODE", "paused" if hosted else "development").strip().lower()
    if not hosted and mode == "development":
        return Enrollment(mode)
    if mode == "paused":
        return Enrollment(mode)
    size = os.getenv("PRUVS_BETA_LIMIT", "25").strip()
    if mode != "invite" or size not in ("25", "100", "500"):
        return Enrollment("invalid")
    addresses = os.getenv("PRUVS_BETA_EMAILS", "").lower().split(",")
    invited = frozenset(email.strip() for email in addresses)
    if len(invited)>int(size) or any(len(e)>254 or not re.fullmatch(r"[^\s@,]+@[^\s@,]+\.[^\s@,]+",e) for e in invited):
        return Enrollment("invalid")
    return Enrollment(mode,int(size),invited)


def require_invitation(email):
    policy=enrollment()
    if policy.mode=="development":
        return
    if policy.mode=="invite" and (email or "").strip().lower() in policy.invitations:
        return
    raise ValueError("New registrations are restricted during the Pruvs beta. Sign in if you already have an account.")
