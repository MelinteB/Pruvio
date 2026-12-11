"""Fail-closed test-mode write gate. Never enables live billing writes."""
from .platform_admin_policy import PolicyDenied


def require_test_write(*, enabled: bool, stage: bool, production: bool, mode: str,
                       key_is_test: bool, core_database: str, business_database: str,
                       confirmation: str, action: str):
    if (not enabled or not stage or production or mode != 'test' or not key_is_test
            or core_database != 'pruvs_core_staging'
            or business_database != 'pruvs_business_staging'):
        raise PolicyDenied('Administrator catalog writes are restricted to isolated Stripe test mode')
    if action not in ('save','publish','attach') or confirmation != 'TEST_ONLY_'+action.upper():
        raise PolicyDenied('Explicit test-mode action confirmation required')


def require_no_linked_subscribers(linked: int):
    # Existing catalogs key entitlements by plan name, not immutable offer
    # versions. A new Price alone cannot guarantee unchanged entitlements.
    if linked:
        raise PolicyDenied('Existing linked subscribers require a versioned migration policy')
