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

def test_direct_return_requires_os_code_and_originating_device(auth,monkeypatch):
    from app.react_app import social_auth as social
    from starlette.requests import Request
    import re
    monkeypatch.setattr(social,'_ensure_provider',lambda p:None)
    monkeypatch.setenv('PRUVS_SOCIAL_AUTH_STATE_SECRET','test-key-'*5)
    app,browser,engine=auth
    params=app.post(PREFIX+'begin-direct',json={'provider':'google','app':'io.pruvs.core.qa'}).json()
    dest='/mobile-return?state='+params['state']+'&app=io.pruvs.core.qa'
    flow={'iat':int(__import__('time').time()),'state':'a'*43,'provider':'google','mode':'login','next':dest}
    req=Request({'type':'http','method':'GET','path':'/','headers':[(b'user-agent',b'Android')],'query_string':b''})
    with Session(engine) as db:
        with pytest.raises(Exception):mobile.start_direct(db,'yahoo',dest,dict(flow))
        mobile.start_direct(db,'google',dest,flow)
        assert mobile.read_direct(db,'google','a'*43)==flow
        with pytest.raises(Exception):mobile.read_direct(db,'yahoo','a'*43)
        with pytest.raises(Exception):mobile.start_direct(db,'google',dest,dict(flow))
        page=mobile.finish_direct(db,flow,db.get(User,5),req)
        code=re.search(r'code=([A-Za-z0-9_-]{43})',page.body.decode()).group(1)
        assert 'package=io.pruvs.core.qa' in page.body.decode()
        assert 'set-cookie' not in page.headers
        assert 'no-store'==page.headers['cache-control']
    assert app.post(PREFIX+'direct-status',json=params).json()=={'pending':True,'return_ready':True}
    assert app.post(PREFIX+'resume',json=params).status_code==400
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==400
    assert browser.post(PREFIX+'exchange-direct',json={**params,'code':code}).status_code==400
    assert app.post(PREFIX+'exchange-direct',json={**params,'code':'x'*43}).status_code==400
    assert app.post(PREFIX+'exchange-direct',json={**params,'verifier':'z'*43,'code':code}).status_code==400
    binding=app.cookies.get(mobile.BINDING)
    result=app.post(PREFIX+'exchange-direct',json={**params,'code':code})
    assert result.status_code==200 and result.json()['user']['id']==5
    app.cookies.clear();app.cookies.set(mobile.BINDING,binding)
    assert app.post(PREFIX+'exchange-direct',json={**params,'code':code}).status_code==400

def test_direct_enrollment_preserves_explicit_approval(auth,monkeypatch):
    from app.react_app import social_auth as social
    monkeypatch.setattr(social,'_ensure_provider',lambda p:None)
    monkeypatch.setenv('PRUVS_SOCIAL_AUTH_STATE_SECRET','test-key-'*5)
    app,browser,engine=auth
    params=app.post(PREFIX+'begin-direct',json={'provider':'yahoo','app':'io.pruvs.core.qa'}).json()
    dest='/mobile-return?state='+params['state']+'&app=io.pruvs.core.qa'
    flow={'iat':int(__import__('time').time()),'state':'b'*43,'provider':'yahoo','mode':'login','next':dest}
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==400
    with Session(engine) as db:
        mobile.start_direct(db,'yahoo',dest,flow)
        mobile.enroll_direct(db,flow)
    assert app.post(PREFIX+'direct-status',json=params).json()=={'enrollment':True}
    assert app.post(PREFIX+'resume',json=params).status_code==202
    assert browser.post(PREFIX+'approve',json={'state':params['state']}).status_code==200
    assert app.post(PREFIX+'resume',json=params).status_code==200

@pytest.mark.parametrize('address,route',[('fixture@example.test','link'),('fresh@example.test','register')])
def test_native_onboarding_only_in_bound_app(auth,monkeypatch,address,route):
    from app.react_app import social_auth as social
    from starlette.requests import Request
    from urllib.parse import parse_qs,urlsplit
    monkeypatch.setattr(social,'_ensure_provider',lambda p:None)
    monkeypatch.setenv('PRUVS_SOCIAL_AUTH_STATE_SECRET','test-key-'*5)
    app,browser,engine=auth
    social.SocialAccount.__table__.create(engine,checkfirst=True)
    params=app.post(PREFIX+'begin-direct',json={'provider':'google','app':'io.pruvs.core.qa'}).json()
    dest='/mobile-return?state='+params['state']+'&app=io.pruvs.core.qa'
    flow={'iat':int(__import__('time').time()),'state':'a'*43,'provider':'google','mode':'login','next':dest,
          'native_enrollment':True,'auth_tab':True}
    req=Request({'type':'http','method':'GET','path':'/','headers':[],'query_string':b''})
    with Session(engine) as db:
        mobile.start_direct(db,'google',dest,flow)
        page=social._finish_verified_identity('google',dict(subject='abc',name='Test',email=address,verified=True),flow,req,db)
        assert page.status_code==303 and 'set-cookie' not in page.headers
        dest=page.headers['location']
        assert dest.startswith('io.pruvs.core.qa://auth/complete#') and address not in dest
        assert mobile.duplicate_direct(db,flow,req).headers['location']==dest
        code=parse_qs(urlsplit(dest).fragment)['code'][0]
    payload={**params,'code':code}
    assert browser.post(PREFIX+'exchange-direct',json=payload).status_code==400
    result=app.post(PREFIX+'exchange-direct',json=payload)
    assert result.json()=={'enrollment':route}
    assert social._unseal(app.cookies[social.SIGNUP_COOKIE],max_age=900)['email']==address
    assert 'pruvs_session' not in app.cookies
    assert app.post(PREFIX+'exchange-direct',json=payload).status_code==400

@pytest.mark.parametrize('case',['login','wrong-key','expired','disable','reset','inactive','other-client','replay'])
def test_device_signin_after_logout(auth,case):
    import base64
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from app.models.push_notification import PushDevice
    from app.react_app.auth import revoke, revoke_user
    from app.react_app.device_login import BIND, LOGIN
    app,owner,engine=auth
    PushDevice.__table__.create(engine,checkfirst=True)
    root=PREFIX+'biometric/'
    device='f'*64
    key=ec.generate_private_key(ec.SECP256R1())
    def proof(action,nonce,private):
        message=f'pruvs-android-v1:{action}:{device}:{nonce}'.encode()
        sig=private.sign(message,ec.ECDSA(hashes.SHA256()))
        return dict(nonce=nonce,device=device,signature=base64.b64encode(sig).decode())
    assert app.post(root+'setup',json={'device':device}).status_code==401
    nonce=owner.post(root+'setup',json={'device':device}).json()['nonce']
    public=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    enroll=dict(**proof('enroll',nonce,key),public_key=base64.b64encode(public).decode())
    assert owner.post(root+'enroll',json=enroll).json()=={'enabled':True}
    assert owner.post(root+'enroll',json=enroll).status_code==401
    if case=='disable':
        assert owner.post(root+'disable',json={'device':device}).json()=={'enabled':False}
        assert app.post(root+'challenge',json={'device':device}).status_code==401
        return
    with Session(engine) as db:
        revoke(db,digest('browser'))
        db.commit()
        assert db.query(ReactSession).count()==0
    nonce=app.post(root+'challenge',json={'device':device}).json()['nonce']
    binding=app.cookies[BIND]
    body=proof('login',nonce,ec.generate_private_key(ec.SECP256R1()) if case=='wrong-key' else key)
    with Session(engine) as db:
        if case=='expired':db.query(ReactChallenge).filter_by(purpose=LOGIN).update({'expires_at':datetime.utcnow()-timedelta(seconds=1)})
        if case=='reset':revoke_user(db,5)
        if case=='inactive':db.get(User,5).status='blocked'
        db.commit()
    result=(owner if case=='other-client' else app).post(root+'login',json=body)
    if case in ('login','replay'):
        assert result.json()['user']['id']==5 and result.json()['csrf']
        assert app.cookies.get('pruvs_session') and app.cookies.get('pruvs_session')!='browser'
        if case=='replay':
            app.cookies.clear()
            app.cookies.set(BIND,binding)
            assert app.post(root+'login',json=body).status_code==401
    else:
        assert result.status_code==401
        with Session(engine) as db:assert db.query(ReactSession).count()==0


def test_linkedin_duplicate_waits_for_verified_first_callback(auth,monkeypatch):
    import time
    from urllib.parse import urlsplit, parse_qs
    from starlette.requests import Request
    from app.react_app import social_auth as social
    monkeypatch.setattr(social,'_ensure_provider',lambda p:None)
    monkeypatch.setenv('PRUVS_SOCIAL_AUTH_STATE_SECRET','test-key-'*5)
    app,browser,engine=auth
    params=app.post(PREFIX+'begin-direct',json={'provider':'linkedin','app':'io.pruvs.core.qa'}).json()
    dest='/mobile-return?state='+params['state']+'&app=io.pruvs.core.qa'
    flow={'iat':int(time.time()),'state':'a'*43,'provider':'linkedin','mode':'login',
          'next':dest,'auth_tab':True,'native_enrollment':True}
    req=Request({'type':'http','method':'GET','path':'/','headers':[],'query_string':b''})
    elapsed=[0.0]
    def finish_later(seconds):
        elapsed[0]+=seconds
        if elapsed[0]>=1.67:
            with Session(engine) as first:
                mobile.finish_direct(first,flow,first.get(User,5),req)
    with Session(engine) as db:
        mobile.start_direct(db,'linkedin',dest,flow)
        with monkeypatch.context() as clock:
            clock.setattr(time,'sleep',finish_later)
            clock.setattr(time,'monotonic',lambda:elapsed[0])
            result=mobile.duplicate_direct(db,flow,req)
        assert result.status_code==303 and 1.67<=elapsed[0]<=2.25
        fields=parse_qs(urlsplit(result.headers['location']).fragment)
        assert fields['state']==[params['state']]
        payload={**params,'code':fields['code'][0]}
    assert browser.post(PREFIX+'exchange-direct',json=payload).status_code==400
    assert app.post(PREFIX+'exchange-direct',json=payload).json()['user']['id']==5
    assert app.post(PREFIX+'exchange-direct',json=payload).status_code==400


def test_linkedin_uses_complete_verified_identity_without_second_fetch(monkeypatch):
    from app.react_app import social_auth as social
    identity={'subject':'test-subject','email':'demo@example.test','verified':True,'name':'Demo'}
    calls=[]
    def fetch(url,**kwargs):
        calls.append(url)
        return {'id_token':'test', 'access_token':'test'}
    monkeypatch.setattr(social,'_fetch',fetch)
    monkeypatch.setattr(social,'_oidc_identity',lambda *args:identity)
    assert social._oauth_identity('linkedin','code','id','secret','https://example.test',{'nonce':'n'})==identity
    assert calls==[social.TOKEN['linkedin']]
