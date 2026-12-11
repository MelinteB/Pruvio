"""Issue #81 domain policy, not an authentication endpoint.

Call only with server-verified session claims, current database state and a
server-side authorization decision. No Stripe requests or database mutations.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


class PolicyDenied(ValueError):
    pass


@dataclass(frozen=True)
class PlatformGrant:
    staff_id: str
    staff_active: bool
    email_verified: bool
    revoked: bool
    version: int


@dataclass(frozen=True)
class PlatformSession:
    staff_id: str
    audience: str
    grant_version: int
    mfa_at: datetime | None = None


def require_platform(grant: PlatformGrant | None, session: PlatformSession,
                     *, privileged: bool = False, now: datetime | None = None):
    if (grant is None or not grant.staff_active or not grant.email_verified
            or grant.revoked or session.audience != 'pruvs-business-admin'
            or grant.staff_id != session.staff_id
            or grant.version != session.grant_version):
        raise PolicyDenied('Platform administrator permission required')
    if privileged:
        current = now or datetime.now(timezone.utc)
        verified = session.mfa_at
        if (verified is None or verified.tzinfo is None or current.tzinfo is None
                or not timedelta(0) <= current - verified <= timedelta(minutes=5)):
            raise PolicyDenied('Recent MFA required')


def require_admin_retained(active_admin_ids: set[str], target_id: str):
    """Use under the same DB transaction and lock as the role change."""
    if target_id in active_admin_ids and len(active_admin_ids) <= 1:
        raise PolicyDenied('Cannot remove the final active platform administrator')


@dataclass(frozen=True)
class PriceTerms:
    amount_minor: int
    currency: str
    interval: str
    interval_count: int = 1

    def __post_init__(self):
        if (type(self.amount_minor) is not int or self.amount_minor < 0
                or self.currency != 'ron' or self.interval not in ('month', 'year')
                or type(self.interval_count) is not int or self.interval_count != 1):
            raise PolicyDenied('Invalid RON subscription price terms')


def price_revision_required(previous: PriceTerms, proposed: PriceTerms) -> bool:
    """Stripe Price terms are immutable. Existing subscribers are not migrated."""
    return previous != proposed


def require_billing_mode(*, expected_live: bool, actual_live: bool,
                         billing_impact: bool, live_authorized: bool = False):
    """live_authorized must come from a separately validated server decision."""
    if expected_live != actual_live:
        raise PolicyDenied('Stripe mode mismatch')
    if actual_live and billing_impact and not live_authorized:
        raise PolicyDenied('Live billing change requires explicit authorization')


def change_strategy(*, current_tier: int, target_tier: int,
                    current: PriceTerms, target: PriceTerms) -> str:
    """Return policy only; never grant entitlement before confirmed payment.

    Cross-interval, same-tier repricing and contradictory tier/price changes
    need a separate explicit migration policy rather than an implicit charge.
    """
    if current == target and current_tier == target_tier:
        return 'no_change'
    if (current.interval, current.interval_count) != (target.interval, target.interval_count):
        return 'review_required'
    if target_tier > current_tier and target.amount_minor >= current.amount_minor:
        return 'upgrade_after_payment'
    if target_tier < current_tier and target.amount_minor <= current.amount_minor:
        return 'downgrade_at_period_end'
    return 'review_required'


def effective_script(custom: str | None, published: str | None, fallback: str) -> str:
    """Retain merchant-specific overrides and unchanged fallback until publication."""
    return next(value.strip() for value in (custom, published, fallback)
                if value and value.strip())
