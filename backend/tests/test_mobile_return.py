"""Synthetic isolated clients. No provider, email or production access."""
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models.case import Case
from app.models import document, message, reminder, receipt_item
from app.models.passkey_credential import PasskeyCredential
from app.models.push_notification import PushGrant
from app.models.react_session import ReactSession, ReactRateLimit, ReactChallenge
from app.models.user import User
from app.react_app import mobile_return as mobile
from app.react_app.auth import digest

PREFIX='/api/v1/mobile/'

@pytest.fixture
def auth(monkeypatch):
    monkeypatch.setenv('PUBLIC_BASE_URL','https://testserver')
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    for model in (ReactSession,ReactRateLimit,ReactChallenge,User,PushGrant):
        model.__table__.create(engine)
    api=FastAPI()
    api.include_router(mobile.router)
    def sessions():
        with Session(engine,autoflush=False,expire_on_commit=False) as db:
            yield db
    api.dependency_overrides[mobile.get_db]=sessions
    with Session(engine) as db:
        db.add(User(id=5,email='fixture@example.test',status='active',phone_number='+40000000000',username='fixture',username_key='fixture'))
        db.add(ReactSession(token_hash=digest('browser'),user_id=5,csrf_hash=digest('csrf'),
                            expires_at=datetime.utcnow()+timedelta(days=1)))
        db.commit()
    with TestClient(api,base_url='https://testserver') as app, TestClient(api,base_url='https://testserver') as browser:
        browser.cookies.set('pruvs_session','browser')
        browser.headers.update({'X-CSRF-Token':'csrf','X-Pruvs-User':'5'})
        yield app,browser,engine
    engine.dispose()

def test_approved_return_is_single_use_and_device_bound(auth):
    app,browser,_=auth
    params=app.post(PREFIX+'begin').json()
    approve={'state':params['state']}
    assert app.post(PREFIX+'approve',json=approve).status_code==401
    assert browser.post(PREFIX+'approve',json=approve,headers={'X-CSRF-Token':'invalid'}).status_code==403
    params.update(browser.post(PREFIX+'approve',json=approve).json())
    assert browser.post(PREFIX+'approve',json=approve).status_code==400
    assert browser.post(PREFIX+'exchange',json=params).status_code==400
    for field in ('verifier','code','state'):
        bad={**params,field:'a'*len(params[field])}
        assert app.post(PREFIX+'exchange',json=bad).status_code==400
    binding=app.cookies.get(mobile.BINDING)
    result=app.post(PREFIX+'exchange',json=params)
    assert result.status_code==200 and result.json()['user']['id']==5
    assert app.cookies.get('pruvs_session')!='browser'
    assert app.cookies.get('pruvs_csrf')==result.json()['csrf']
    app.cookies.clear()
    app.cookies.set(mobile.BINDING,binding)
    assert app.post(PREFIX+'exchange',json=params).status_code==400

@pytest.mark.parametrize('reason',['expired','revoked','disabled'])
def test_invalid_return_is_rejected(auth,reason):
    app,browser,engine=auth
    params=app.post(PREFIX+'begin').json()
    params.update(browser.post(PREFIX+'approve',json={'state':params['state']}).json())
    with Session(engine) as db:
        if reason=='expired':db.get(ReactChallenge,params['state']).expires_at=datetime.utcnow()-timedelta(seconds=1)
        elif reason=='revoked':db.delete(db.get(ReactSession,digest('browser')))
        else:db.get(User,5).status='inactive'
        db.commit()
    assert app.post(PREFIX+'exchange',json=params).status_code==400
    assert not app.cookies.get('pruvs_session')

def test_verified_return_rejects_other_browser_account(auth):
    app,browser,engine=auth
    params=app.post(PREFIX+'begin-verified',json={'email':'other@example.test'}).json()
    assert browser.get(PREFIX+'check',params={'state':params['state']}).json()=={'matches':False}
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==400
    assert not app.cookies.get('pruvs_session')
    with Session(engine) as db:
        db.get(User,5).email='other@example.test'
        db.commit()
    assert browser.get(PREFIX+'check',params={'state':params['state']}).json()=={'matches':True}
    params.update(browser.post(PREFIX+'approve',json={'state':params['state']}).json())
    assert app.post(PREFIX+'exchange',json=params).status_code==200

def test_verified_return_accepts_case_normalized_email(auth):
    app,browser,_=auth
    params=app.post(PREFIX+'begin-verified',json={'email':' FIXTURE@example.test '}).json()
    assert browser.get(PREFIX+'check',params={'state':params['state']}).json()=={'matches':True}
    params.update(browser.post(PREFIX+'approve',json={'state':params['state']}).json())
    assert app.post(PREFIX+'exchange',json=params).json()['user']['email']=='fixture@example.test'

def test_provider_return_does_not_require_email_and_is_bound_to_app(auth):
    app,browser,_=auth
    params=app.post(PREFIX+'begin-provider').json()
    assert app.post(PREFIX+'resume',json=params).status_code==202
    assert browser.post(PREFIX+'resume',json=params).status_code==400
    assert browser.get(PREFIX+'check',params={'state':params['state']}).json()=={'matches':True,'provider_selected':True}
    assert app.post(PREFIX+'approve',json={'state':params['state']}).status_code==401
    assert browser.post(PREFIX+'approve',json={'state':params['state']},headers={'X-CSRF-Token':'wrong'}).status_code==403
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).json()=={'approved':True}
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==400
    assert browser.post(PREFIX+'resume',json=params).status_code==400
    assert app.post(PREFIX+'resume',json={**params,'verifier':'z'*43}).status_code==400
    assert app.post(PREFIX+'exchange',json={**params,'code':'x'*43}).status_code==400
    binding=app.cookies.get(mobile.BINDING)
    result=app.post(PREFIX+'resume',json=params)
    assert result.status_code==200 and result.json()['user']['email']=='fixture@example.test'
    app.cookies.clear()
    app.cookies.set(mobile.BINDING,binding)
    assert app.post(PREFIX+'resume',json=params).status_code==400

def test_resume_cannot_bypass_previous_email_bound_flow(auth):
    app,browser,_=auth
    params=app.post(PREFIX+'begin-verified',json={'email':'fixture@example.test'}).json()
    approved=browser.post(PREFIX+'approve',json={'state':params['state']}).json()
    assert app.post(PREFIX+'resume',json=params).status_code==400
    assert app.post(PREFIX+'exchange',json={**params,**approved}).status_code==200

def test_provider_return_rejects_revoked_browser_session(auth):
    app,browser,engine=auth
    params=app.post(PREFIX+'begin-provider').json()
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==200
    with Session(engine) as db:
        db.delete(db.get(ReactSession,digest('browser')))
        db.commit()
    assert app.post(PREFIX+'resume',json=params).status_code==400
    assert not app.cookies.get('pruvs_session')
