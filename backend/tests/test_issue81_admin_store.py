from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from business.platform_admin_policy import PlatformSession, PolicyDenied
from business.platform_admin_store import (authorize, create_script_revision, current_grant,
    grant_platform_role, publish_script_revision, resolve_script, revoke_platform_role)

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)
ADMIN = PlatformSession('a', 'pruvs-business-admin', 1, NOW)


@pytest.fixture
def db():
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        conn.exec_driver_sql('PRAGMA foreign_keys=ON')
        conn.exec_driver_sql('CREATE TABLE merchant_staff (id VARCHAR(36) PRIMARY KEY, '
                             'email TEXT, active BOOLEAN, role TEXT, merchant_id TEXT)')
        conn.exec_driver_sql("INSERT INTO merchant_staff VALUES ('a','a@example.test',1,'platform_admin','ops'),"
                             "('b','b@example.test',1,'owner','merchant')")
        path = Path(__file__).resolve().parents[1] / 'business_migrations/versions/b22_issue81_admin_foundation.sql'
        conn.connection.driver_connection.executescript(path.read_text())
        conn.exec_driver_sql("INSERT INTO platform_admin_grants (staff_id,verified_email,email_verified_at) "
                             "VALUES ('a','a@example.test',CURRENT_TIMESTAMP)")
    with Session(engine) as session:
        yield session
    engine.dispose()


def grant_b(db):
    assert grant_platform_role(db, ADMIN, 'b', verified_email='b@example.test', verified_at=NOW, now=NOW)
    return PlatformSession('b', 'pruvs-business-admin', 1, NOW)


def test_dual_role_grant_revoke_and_preserve_merchant(db):
    with pytest.raises(PolicyDenied):
        authorize(db, PlatformSession('b', 'pruvs-business-admin', 1, NOW))
    b = grant_b(db)
    authorize(db, b)
    assert db.execute(text("SELECT role, merchant_id FROM merchant_staff WHERE id='b'")).one() == ('owner', 'merchant')
    assert revoke_platform_role(db, ADMIN, 'b', now=NOW)
    with pytest.raises(PolicyDenied):
        authorize(db, b)
    assert grant_platform_role(db, ADMIN, 'b', verified_email='b@example.test', verified_at=NOW, now=NOW)
    assert current_grant(db, 'b').version == 3
    with pytest.raises(PolicyDenied):
        authorize(db, b)
    assert db.execute(text('SELECT count(*) FROM platform_admin_audit')).scalar_one() == 3


def test_last_admin_revoke_denied(db):
    with pytest.raises(PolicyDenied):
        revoke_platform_role(db, ADMIN, 'a', now=NOW)
    assert not current_grant(db, 'a').revoked


def test_wrong_email_and_changed_email_fail_closed(db):
    with pytest.raises(PolicyDenied):
        grant_platform_role(db, ADMIN, 'b', verified_email='other@example.test', verified_at=NOW, now=NOW)
    b = grant_b(db)
    db.execute(text("UPDATE merchant_staff SET email='new@example.test' WHERE id='b'"))
    with pytest.raises(PolicyDenied):
        authorize(db, b)


def test_revoked_actor_cannot_publish(db):
    b = grant_b(db)
    revoke_platform_role(db, ADMIN, 'b', now=NOW)
    with pytest.raises(PolicyDenied):
        create_script_revision(db, b, 'en', 'new', now=NOW)


def test_ai_draft_publish_restore_and_localization(db):
    first = create_script_revision(db, ADMIN, 'en', 'first', now=NOW)
    assert resolve_script(db, 'en', None, 'legacy') == 'legacy'
    with pytest.raises(PolicyDenied):
        publish_script_revision(db, ADMIN, 'ro', first, now=NOW)
    publish_script_revision(db, ADMIN, 'en', first, now=NOW)
    assert resolve_script(db, 'en', None, 'legacy') == 'first'
    assert resolve_script(db, 'ro', None, 'legacy') == 'legacy'
    second = create_script_revision(db, ADMIN, 'en', 'second', now=NOW)
    publish_script_revision(db, ADMIN, 'en', second, now=NOW)
    assert resolve_script(db, 'en', 'merchant custom', 'legacy') == 'merchant custom'
    assert resolve_script(db, 'en', None, 'legacy') == 'second'
    publish_script_revision(db, ADMIN, 'en', first, now=NOW)
    assert resolve_script(db, 'en', None, 'legacy') == 'first'
    assert db.execute(text('SELECT count(*) FROM platform_ai_script_versions')).scalar_one() == 2
    assert db.execute(text('SELECT count(*) FROM platform_admin_audit')).scalar_one() == 5


def test_store_requires_recent_mfa(db):
    stale = PlatformSession('a', 'pruvs-business-admin', 1)
    with pytest.raises(PolicyDenied):
        create_script_revision(db, stale, 'en', 'new', now=NOW)


def test_transaction_rollback_keeps_audit_and_grant_consistent(db):
    grant_b(db)
    db.rollback()
    assert current_grant(db, 'b') is None
    assert db.execute(text('SELECT count(*) FROM platform_admin_audit')).scalar_one() == 0
