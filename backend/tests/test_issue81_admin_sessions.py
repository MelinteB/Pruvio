from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from business.platform_admin_policy import PolicyDenied
from business.platform_admin_sessions import start_challenge, finish_challenge, read_session
from business.platform_admin_store import revoke_platform_role

KEY = 'x' * 64
ROOT = Path(__file__).resolve().parents[1] / 'business_migrations/versions'


@pytest.fixture
def db():
    e = create_engine('sqlite://')
    with e.begin() as c:
        c.exec_driver_sql('PRAGMA foreign_keys=ON')
        c.exec_driver_sql('CREATE TABLE merchant_staff (id VARCHAR(36) PRIMARY KEY, email TEXT, active BOOLEAN, role TEXT, password_hash TEXT)')
        c.exec_driver_sql("INSERT INTO merchant_staff VALUES ('a','a@example.test',1,'owner','hash-a'), ('b','b@example.test',1,'owner','hash-b')")
        for name in ('b22_issue81_admin_foundation.sql','b23_issue81_admin_sessions.sql'):
            c.connection.driver_connection.executescript((ROOT / name).read_text())
    with Session(e) as s:
        yield s
    e.dispose()


def staff(id='a'):
    return SimpleNamespace(id=id, email=id+'@example.test', active=True, password_hash='hash-'+id)


def start(db, id='a'):
    return start_challenge(db, staff(id), KEY, bootstrap_email='a@example.test', bootstrap_enabled=True)


def finish(db, c, code):
    return finish_challenge(db, c, code, KEY, bootstrap_email='a@example.test', bootstrap_enabled=True)


def test_first_admin_requires_explicit_config_and_email_code(db):
    with pytest.raises(PolicyDenied):
        start_challenge(db, staff(), KEY)
    with pytest.raises(PolicyDenied):
        start(db,'b')
    challenge, code = start(db)
    assert db.execute(text('SELECT count(*) FROM platform_admin_grants')).scalar_one() == 0
    assert finish(db, challenge, 'wrong') is None
    token = finish(db, challenge, code)
    assert token and read_session(db, token, KEY).staff_id == 'a'
    assert finish(db, challenge, code) is None
    assert db.execute(text("SELECT role FROM merchant_staff WHERE id='a'")).scalar_one() == 'owner'
    with pytest.raises(PolicyDenied):
        start_challenge(db, staff('b'), KEY, bootstrap_email='b@example.test', bootstrap_enabled=True)


def test_otp_attempt_limit(db):
    c, code = start(db)
    for _ in range(5):
        assert finish(db, c, 'wrong') is None
        db.commit()
    assert finish(db, c, code) is None


def test_otp_expiry(db):
    c, code = start_challenge(db, staff(), KEY, bootstrap_email='a@example.test', bootstrap_enabled=True, now=100)
    assert finish_challenge(db, c, code, KEY, bootstrap_email='a@example.test', bootstrap_enabled=True, now=400) is None


def test_password_change_invalidates_challenge_and_session(db):
    c, code = start(db)
    token = finish(db, c, code)
    c, code = start(db)
    db.execute(text("UPDATE merchant_staff SET password_hash='new' WHERE id='a'"))
    assert finish(db,c,code) is None
    with pytest.raises(PolicyDenied):
        read_session(db,token,KEY)


def test_legacy_admin_conflict_blocks_bootstrap(db):
    db.execute(text("UPDATE merchant_staff SET role='platform_admin' WHERE id='b'"))
    with pytest.raises(PolicyDenied):
        start(db)


def test_revoked_session_rejected(db):
    c, code = start(db)
    token = finish(db,c,code)
    db.execute(text("UPDATE platform_admin_grants SET revoked_at=CURRENT_TIMESTAMP,auth_version=auth_version+1 WHERE staff_id='a'"))
    with pytest.raises(PolicyDenied):
        read_session(db,token,KEY)
