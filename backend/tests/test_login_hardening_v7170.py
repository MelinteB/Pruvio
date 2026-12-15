"""Core and Business login controls, isolated SQLite ORM databases."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.react_session import ReactRateLimit
from app.react_app.auth import limit
from business import login_security as login
from business import security
from business.merchant_enrollment import MerchantSignupRate
from business.models import Merchant, Staff

SECRET = "test-only-business-signing-key-" + "x" * 40

def request(ip="192.0.2.1"):
    return SimpleNamespace(client=SimpleNamespace(host=ip))

@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(login, "get_settings", lambda: SimpleNamespace(business_jwt_secret=SECRET))
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(business_jwt_secret=SECRET))
    engine = create_engine("sqlite://")
    for model in (ReactRateLimit, Merchant, Staff, MerchantSignupRate):
        model.__table__.create(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()

def test_core_limit_persisted_and_rejects(db):
    for _ in range(3):
        limit(db, request(), "test-login", 3)
    with pytest.raises(HTTPException) as exc:
        limit(db, request(), "test-login", 3)
    assert exc.value.status_code == 429
    row = db.scalars(select(ReactRateLimit)).one()
    assert row.count == 3
    row.reset_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    limit(db, request(), "test-login", 3)
    db.refresh(row)
    assert row.count == 1

def test_merchant_account_limit_across_ips(db):
    for i in range(login.ACCOUNT_LIMIT):
        login.consume_attempts(db, "user@example.test", "192.0.2." + str(i))
    with pytest.raises(HTTPException) as exc:
        login.consume_attempts(db, "user@example.test", "192.0.2.99")
    assert exc.value.status_code == 429
    assert all("@" not in row.bucket_hash for row in db.scalars(select(MerchantSignupRate)))

def test_merchant_ip_limit_across_accounts(db):
    for i in range(login.IP_LIMIT):
        login.consume_attempts(db, str(i) + "@example.test", "192.0.2.1")
    with pytest.raises(HTTPException) as exc:
        login.consume_attempts(db, "other@example.test", "192.0.2.1")
    assert exc.value.status_code == 429

def test_merchant_limit_expires(db):
    now = datetime.utcnow()
    for _ in range(login.ACCOUNT_LIMIT):
        login.consume_attempts(db, "a@example.test", "192.0.2.1", now=now)
    login.consume_attempts(db, "a@example.test", "192.0.2.1", now=now+timedelta(minutes=16))
    assert all(row.attempts == 1 for row in db.scalars(select(MerchantSignupRate)))

def test_failed_login_persists_and_no_account_disclosure(db):
    for email in ("missing@example.test", "blocked@example.test"):
        with pytest.raises(HTTPException) as exc:
            login.authenticate_merchant(SimpleNamespace(email=email,password="wrong"), request(), db)
        assert exc.value.status_code == 401
        assert exc.value.detail == "Invalid credentials"
    assert sum(row.attempts for row in db.scalars(select(MerchantSignupRate))) == 4

def test_existing_merchant_and_role_change(db):
    merchant=Merchant(name="Test",status="active")
    db.add(merchant);db.flush()
    staff=Staff(merchant_id=merchant.id,email="owner@example.test",
                password_hash=security.hasher.hash("correct test password"),role="owner",active=True)
    db.add(staff);db.commit()
    result=login.authenticate_merchant(SimpleNamespace(email=" OWNER@example.test ",password="correct test password"),request(),db)
    credentials=HTTPAuthorizationCredentials(scheme="Bearer",credentials=result["access_token"])
    assert security.merchant_actor(credentials,db).id==staff.id
    staff.role="manager";db.commit()
    with pytest.raises(HTTPException) as exc:
        security.merchant_actor(credentials,db)
    assert exc.value.status_code==401
    token=security.encode_merchant_token(staff)
    merchant.status="suspended";db.commit()
    with pytest.raises(HTTPException) as exc:
        security.merchant_actor(HTTPAuthorizationCredentials(scheme="Bearer",credentials=token),db)
    assert exc.value.status_code==401


def test_separate_platform_login_accepts_same_public_email_without_merchant_privilege(db, monkeypatch):
    from business.admin_identity import admin_identity_email
    from business.pilot_enrollment_v0612 import require_platform_admin
    from business import password_recovery
    public='dual@example.test'
    merchant=Merchant(name='Pending merchant',status='pending')
    ops=Merchant(name='Platform operations',status='active')
    db.add_all([merchant,ops]);db.flush()
    owner=Staff(merchant_id=merchant.id,email=public,password_hash=security.hasher.hash('owner-password'),role='owner',active=False)
    admin=Staff(merchant_id=ops.id,email=admin_identity_email(public),password_hash=security.hasher.hash('admin-password'),role='platform_admin',active=True)
    db.add_all([owner,admin]);db.commit()
    monkeypatch.setattr(password_recovery,'_recovery_eligible',lambda *args:True)
    with pytest.raises(HTTPException) as pending:
        login.authenticate_merchant(SimpleNamespace(email=public,password='owner-password'),request(),db)
    assert pending.value.detail['code']=='MERCHANT_PENDING_APPROVAL'
    with pytest.raises(HTTPException) as wrong:
        login.authenticate_platform_admin(SimpleNamespace(email=public,password='owner-password'),request(),db)
    assert wrong.value.status_code==401
    result=login.authenticate_platform_admin(SimpleNamespace(email=public.upper(),password='admin-password'),request(),db)
    actor=security.merchant_actor(HTTPAuthorizationCredentials(scheme='Bearer',credentials=result['access_token']),db)
    assert require_platform_admin(actor).id==admin.id
    assert not owner.active and merchant.status=='pending'
    with pytest.raises(HTTPException) as wrong_portal:
        login.authenticate_merchant(SimpleNamespace(email=public,password='admin-password'),request(),db)
    assert wrong_portal.value.status_code==401
    with pytest.raises(HTTPException) as hidden:
        login.authenticate_platform_admin(SimpleNamespace(email=admin.email,password='admin-password'),request(),db)
    assert hidden.value.status_code==401
    merchant.status='active';owner.active=True;db.commit()
    token=login.authenticate_merchant(SimpleNamespace(email=public,password='owner-password'),request(),db)['access_token']
    with pytest.raises(HTTPException) as forbidden:
        require_platform_admin(security.merchant_actor(HTTPAuthorizationCredentials(scheme='Bearer',credentials=token),db))
    assert forbidden.value.status_code==403

def test_legacy_admin_can_use_dedicated_portal(db):
    merchant=Merchant(name='Operations',status='active')
    db.add(merchant);db.flush()
    staff=Staff(merchant_id=merchant.id,email='legacy@example.test',password_hash=security.hasher.hash('admin-password'),role='platform_admin',active=True)
    db.add(staff);db.commit()
    assert login.authenticate_platform_admin(SimpleNamespace(email=staff.email,password='admin-password'),request(),db)['access_token']
    with pytest.raises(HTTPException) as exc:
        login.authenticate_merchant(SimpleNamespace(email=staff.email,password='admin-password'),request(),db)
    assert exc.value.status_code==401
