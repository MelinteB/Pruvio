import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from business.platform_admin_policy import (
    PlatformGrant, PlatformSession, PolicyDenied, PriceTerms, change_strategy,
    effective_script, price_revision_required, require_admin_retained,
    require_billing_mode, require_platform,
)

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)
ADMIN = PlatformGrant('staff', True, True, False, 2)
SESSION = PlatformSession('staff', 'pruvs-business-admin', 2, NOW)


def test_dual_role_does_not_depend_on_merchant_role():
    require_platform(ADMIN, SESSION, privileged=True, now=NOW)


@pytest.mark.parametrize('grant,session', [
    (None, SESSION),
    (PlatformGrant('staff', False, True, False, 2), SESSION),
    (PlatformGrant('staff', True, False, False, 2), SESSION),
    (PlatformGrant('staff', True, True, True, 2), SESSION),
    (PlatformGrant('staff', True, True, False, 3), SESSION),
    (ADMIN, PlatformSession('staff', 'pruvs-business-merchant', 2, NOW)),
    (ADMIN, PlatformSession('other', 'pruvs-business-admin', 2, NOW)),
])
def test_admin_fails_closed(grant, session):
    with pytest.raises(PolicyDenied):
        require_platform(grant, session)


@pytest.mark.parametrize('mfa', [None, NOW - timedelta(minutes=6),
    NOW + timedelta(seconds=1), datetime(2026, 12, 11)])
def test_privileged_action_needs_recent_mfa(mfa):
    with pytest.raises(PolicyDenied):
        require_platform(ADMIN, PlatformSession('staff', 'pruvs-business-admin', 2, mfa),
                         privileged=True, now=NOW)


def test_last_admin():
    with pytest.raises(PolicyDenied):
        require_admin_retained({'staff'}, 'staff')
    require_admin_retained({'staff', 'other'}, 'staff')
    require_admin_retained({'staff'}, 'other')


@pytest.mark.parametrize('expected,actual,impact,authorized', [
    (False, True, False, False), (True, False, False, False),
    (True, True, True, False),
])
def test_billing_blocks_mode_mismatch_or_unauthorized_live(expected, actual, impact, authorized):
    with pytest.raises(PolicyDenied):
        require_billing_mode(expected_live=expected, actual_live=actual,
                             billing_impact=impact, live_authorized=authorized)


def test_billing_mode_allows_test_and_live_read_only():
    require_billing_mode(expected_live=False, actual_live=False, billing_impact=True)
    require_billing_mode(expected_live=True, actual_live=True, billing_impact=False)


def test_plan_price_revision_and_upgrade_downgrade():
    plus = PriceTerms(1999, 'ron', 'month')
    pro = PriceTerms(3999, 'ron', 'month')
    assert price_revision_required(plus, pro)
    assert not price_revision_required(plus, plus)
    assert change_strategy(current_tier=1, target_tier=2, current=plus, target=pro) == 'upgrade_after_payment'
    assert change_strategy(current_tier=2, target_tier=1, current=pro, target=plus) == 'downgrade_at_period_end'
    assert change_strategy(current_tier=1, target_tier=1, current=plus, target=pro) == 'review_required'
    assert change_strategy(current_tier=1, target_tier=2, current=plus, target=PriceTerms(39999, 'ron', 'year')) == 'review_required'


@pytest.mark.parametrize('terms', [(-1, 'ron', 'month'), (2000, 'eur', 'month'),
    (True, 'ron', 'month'), (100, 'ron', 'day')])
def test_invalid_price_terms(terms):
    with pytest.raises(PolicyDenied):
        PriceTerms(*terms)


def test_ai_default_does_not_override_custom_or_unpublished():
    assert effective_script('custom', 'published', 'legacy') == 'custom'
    assert effective_script(' ', 'published', 'legacy') == 'published'
    assert effective_script(None, None, 'legacy') == 'legacy'


def test_additive_schema_preserves_existing_staff_and_enforces_language():
    db = sqlite3.connect(':memory:')
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('CREATE TABLE merchant_staff (id VARCHAR(36) PRIMARY KEY, role TEXT, merchant_id TEXT)')
    db.execute("INSERT INTO merchant_staff VALUES ('staff', 'owner', 'merchant')")
    path = Path(__file__).resolve().parents[1] / 'business_migrations/versions/b22_issue81_admin_foundation.sql'
    db.executescript(path.read_text())
    assert db.execute('SELECT * FROM merchant_staff').fetchall() == [('staff', 'owner', 'merchant')]
    assert db.execute('SELECT count(*) FROM platform_admin_grants').fetchone()[0] == 0
    db.execute("INSERT INTO platform_ai_script_versions (id,language,script,created_by_staff_id) VALUES ('v1','en','draft','staff')")
    assert db.execute('SELECT count(*) FROM platform_ai_script_publications').fetchone()[0] == 0
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO platform_ai_script_publications (language,version_id,published_by_staff_id) VALUES ('ro','v1','staff')")
    db.execute("INSERT INTO platform_ai_script_publications (language,version_id,published_by_staff_id) VALUES ('en','v1','staff')")
    assert db.execute('SELECT version_id FROM platform_ai_script_publications').fetchone()[0] == 'v1'
    db.close()
