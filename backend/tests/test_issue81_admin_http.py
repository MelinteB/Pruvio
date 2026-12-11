"""HTTP integration tests using real application models and isolated SQLite.

Email transport is stubbed; real Resend, PostgreSQL and Stripe must still be
verified in the staging deployment.
"""
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from business import platform_admin_portal as portal, login_security
from business.models import Merchant, Staff
from business.merchant_enrollment import MerchantSignup, MerchantSignupRate, UTC
from business.security import hasher

ROOT=Path(__file__).resolve().parents[1]/'business_migrations/versions'
KEY='x'*64
PASSWORD='test-only-password-123'


@pytest.fixture
def fixture(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    with engine.begin() as conn:
        conn.exec_driver_sql('PRAGMA foreign_keys=ON')
        for cls in (Merchant,Staff,MerchantSignup,MerchantSignupRate):
            cls.__table__.create(conn)
        for name in ('b22_issue81_admin_foundation.sql','b23_issue81_admin_sessions.sql'):
            conn.connection.driver_connection.executescript((ROOT/name).read_text())
    with Session(engine) as db:
        db.add_all([Merchant(id='m1',name='Merchant A'),Merchant(id='m2',name='Merchant B')])
        db.flush()
        for id,email,merchant,role in [('a','a@example.test','m1','owner'),('b','b@example.test','m2','owner'),('c','c@example.test','m1','staff')]:
            db.add(Staff(id=id,email=email,merchant_id=merchant,role=role,active=True,password_hash=hasher.hash(PASSWORD)))
        db.add(MerchantSignup(id='signup-b',owner_email='b@example.test',owner_password_hash='placeholder',
               session_hash='hash',profile={},status='approved',merchant_id='m2',email_verified_at=UTC()))
        db.commit()
    monkeypatch.setenv('PRUVS_BUSINESS_ADMIN_V2_ENABLED','true')
    monkeypatch.setenv('PRUVS_ADMIN_V2_BOOTSTRAP_ENABLED','true')
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_STAGING_ADMIN_EMAIL','a@example.test')
    monkeypatch.setattr(portal,'key',lambda:KEY)
    monkeypatch.setattr(login_security,'get_settings',lambda:SimpleNamespace(business_jwt_secret=KEY))
    codes={}
    monkeypatch.setattr(portal,'send_code',lambda email,code,challenge:codes.update({challenge:code}))
    def session():
        with Session(engine,autoflush=False) as db:
            yield db
    app=FastAPI()
    app.include_router(portal.router)
    app.dependency_overrides[portal.get_db]=session
    with TestClient(app) as client:
        yield client,codes,engine
    engine.dispose()


def login(client,codes,email='a@example.test'):
    r=client.post('/business-admin/api/login',json={'email':email,'password':PASSWORD})
    assert r.status_code==200,r.text
    challenge=r.json()['challenge']
    assert 'access_token' not in r.json()
    r=client.post('/business-admin/api/verify',json={'challenge':challenge,'code':codes[challenge]})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['access_token']}


def test_feature_flag_and_no_unauthenticated_data(fixture,monkeypatch):
    c,_,_=fixture
    assert c.get('/business-admin/login').status_code==200
    assert c.get('/business-admin/api/users').status_code==401
    assert c.get('/business-admin/api/billing').status_code==401
    monkeypatch.setenv('PRUVS_BUSINESS_ADMIN_V2_ENABLED','false')
    assert c.get('/business-admin/login').status_code==404


def test_owner_denied_bootstrap_and_role_preserved(fixture):
    c,codes,engine=fixture
    assert c.post('/business-admin/api/login',json={'email':'b@example.test','password':PASSWORD}).status_code==401
    h=login(c,codes)
    assert c.get('/business-admin/api/me',headers=h).json()['id']=='a'
    r=c.get('/business-admin/api/users?q=merchant%20a',headers=h)
    assert r.status_code==200,r.text
    assert {x['id'] for x in r.json()}=={'a','c'}
    assert next(x for x in r.json() if x['id']=='a')['platform_admin']
    assert r.headers.get('cache-control')=='no-store'
    with Session(engine) as db:
        assert db.get(Staff,'a').role=='owner'


def test_grant_revoke_immediately_denies_old_token(fixture):
    c,codes,_=fixture
    h=login(c,codes)
    assert c.post('/business-admin/api/users/c/grant',headers=h,json={'confirm':'c'}).status_code==409
    assert c.post('/business-admin/api/users/b/grant',headers=h,json={'confirm':'b'}).status_code==200
    bh=login(c,codes,'b@example.test')
    assert c.get('/business-admin/api/me',headers=bh).status_code==200
    assert c.post('/business-admin/api/users/b/revoke',headers=h,json={'confirm':'b'}).status_code==200
    assert c.get('/business-admin/api/me',headers=bh).status_code==401
    assert c.post('/business-admin/api/users/a/revoke',headers=h,json={'confirm':'a'}).status_code==403


def test_script_and_suspend_preserve_merchant(fixture):
    c,codes,engine=fixture
    h=login(c,codes)
    r=c.post('/business-admin/api/ai-scripts',headers=h,json={'language':'ro','script':'Test draft'})
    assert r.status_code==200,r.text
    version=r.json()['version']
    assert c.post('/business-admin/api/ai-scripts/publish',headers=h,json={'language':'ro','version':version,'confirm':False}).status_code==422
    assert c.post('/business-admin/api/ai-scripts/publish',headers=h,json={'language':'ro','version':version,'confirm':True}).status_code==200
    assert c.get('/business-admin/api/ai-scripts',headers=h).json()['versions'][0]['published']
    assert c.post('/business-admin/api/users/b/suspend',headers=h,json={'confirm':'b'}).status_code==409
    assert c.post('/business-admin/api/users/c/suspend',headers=h,json={'confirm':'c'}).status_code==200
    with Session(engine) as db:
        assert not db.get(Staff,'c').active
        assert db.get(Staff,'c').merchant_id=='m1'
        assert db.get(Staff,'a').active
