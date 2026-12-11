"""Isolate password recovery eligibility; no production DB or email calls."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


@pytest.mark.parametrize("active,role,status,verified,expected", [
    (True, "owner", "active", False, True),
    (True, "platform_admin", "active", False, True),
    (False, "owner", "pending", True, True),
    (False, "owner", "pending", False, False),
    (False, "owner", "active", True, False),
    (False, "manager", "pending", True, False),
    (False, "platform_admin", "pending", True, False),
    (True, "owner", "suspended", True, False),
    (False, "owner", "suspended", True, False),
    (True, "owner", "pending", True, False),
])
def test_recovery_eligibility(active, role, status, verified, expected):
    from business.password_recovery import _recovery_eligible
    db = Mock()
    db.get.return_value = SimpleNamespace(status=status)
    db.scalar.return_value = "verified-signup" if verified else None
    staff = SimpleNamespace(active=active, role=role, merchant_id="m", email="owner@example.test")
    assert _recovery_eligible(db, staff) is expected
    assert staff.active is active


def test_missing_staff_is_ineligible():
    from business.password_recovery import _recovery_eligible
    db = Mock()
    assert _recovery_eligible(db, None) is False
    db.get.assert_not_called()
