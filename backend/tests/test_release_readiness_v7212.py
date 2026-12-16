"""Isolated release journey tests. No real mail, payment, or merchant database calls."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from business import merchant_enrollment as enrollment, password_recovery as recovery, security, login_security
from business.db import Base
from business.models import Merchant, Staff
from business.merchant_reviews import MerchantDecision, decide_merchant_review
from business.schemas import LoginIn

def test_full_merchant_enrollment_recovery_and_session_revocation(monkeypatch):
    # All records belong to an in-memory database; email delivery is captured locally.
    from business import main
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    cfg=SimpleNamespace(business_jwt_secret='isolated-release-ci-key-not-for-live-use-12345')
    for module in (security, recovery, login_security):
        monkeypatch.setattr(module,'get_settings',lambda:cfg)
    for k,v in {
      'PRUVS_BUSINESS_MERCHANT_SIGNUP_ENABLED':'true',
      'PRUVS_BUSINESS_PASSWORD_RESET_ENABLED':'true',
      'PRUVS_BUSINESS_OTP_SECRET':'isolated-ci-otp-secret-not-for-production',
      'RESEND_API_KEY':'ci-only-not-a-real-key',
      'RESEND_FROM_EMAIL':'qa@example.com',
      'PRUVS_BUSINESS_PUBLIC_ORIGIN':'https://staging.example.com',
    }.items():monkeypatch.setenv(k,v)
    codes=[];tokens=[]
    monkeypatch.setattr(enrollment,'send_resend_otp',lambda email,code,*args:codes.append(code))
    monkeypatch.setattr(recovery,'_send_reset',lambda staff:tokens.append(recovery._token(staff)))
    request=SimpleNamespace(client=SimpleNamespace(host='192.0.2.10'))
    password='Initial isolated test password'
    changed='Updated isolated test password'
    latest='Another isolated test password'
    email='release-merchant@example.com'
    signup=enrollment.SignupData(legal_name='QA Example SRL',trade_name='QA Example',tax_id='123456',
        registry_number='J00/123/2026',caen_code='5610',registered_address='Example street 1',
        city='Bucharest',county='Bucharest',postal_code='010101',business_email=email,
        business_phone='+40700000001',category='Restaurant',first_location_name='QA Example',
        first_location_address='Example street 1',first_location_city='Bucharest',
        owner_full_name='Test Owner',owner_email=email,owner_phone='+40700000001',
        owner_position='Owner',password=password,accept_terms=True,acknowledge_privacy=True)
    try:
        with Session(engine) as db:
            result=enrollment.start_enrollment(signup,request,db)
            session={k:result[k] for k in ('signup_id','session_token')}
            assert result['status']=='awaiting_email' and len(codes)==1
        with Session(engine) as db:
            with pytest.raises(HTTPException) as err:enrollment.start_enrollment(signup,request,db)
            assert err.value.status_code==409
        with Session(engine) as db:
            wrong='000000' if codes[0]!='000000' else '111111'
            with pytest.raises(HTTPException) as err:enrollment.verify_otp(enrollment.VerifyCode(**session,code=wrong),db)
            assert err.value.status_code==400
        with Session(engine) as db:
            assert db.get(enrollment.MerchantSignup,session['signup_id']).otp_attempts==1
        with Session(engine) as db:
            verified=enrollment.verify_otp(enrollment.VerifyCode(**session,code=codes[0]),db)
            assert verified['status']=='pending_review'
            merchant_id=verified['merchant_id']
        with Session(engine) as db:
            with pytest.raises(HTTPException) as err:login_security.authenticate_merchant(LoginIn(email=email,password=password),request,db)
            assert err.value.status_code==403 and err.value.detail['code']=='MERCHANT_PENDING_APPROVAL'
        with Session(engine) as db:
            known=recovery.forgot(recovery.RecoveryRequest(email=email),request,db)
        with Session(engine) as db:
            unknown=recovery.forgot(recovery.RecoveryRequest(email='unknown@example.com'),request,db)
            assert known==unknown and len(tokens)==1
        with Session(engine) as db:
            confirmed=recovery.confirm(recovery.RecoveryConfirm(token=tokens[0],new_password=changed),db)
            assert confirmed['ok'] and not confirmed['login_available']
        with Session(engine) as db:
            with pytest.raises(HTTPException) as err:recovery.confirm(recovery.RecoveryConfirm(token=tokens[0],new_password=latest),db)
            assert err.value.status_code==400
        with Session(engine) as db:
            merchant=db.get(Merchant,merchant_id)
            owner=db.scalar(select(Staff).where(Staff.merchant_id==merchant_id))
            assert merchant.status=='pending' and not owner.active
            ops=Merchant(name='QA Operations',status='active');db.add(ops);db.flush()
            admin=Staff(merchant_id=ops.id,email='qa-admin@example.com',password_hash='unused',role='platform_admin',active=True)
            db.add(admin);db.commit()
            assert decide_merchant_review(session['signup_id'],MerchantDecision(action='approve'),admin=admin,db=db)['status']=='approved'
        with Session(engine) as db:
            logged=login_security.authenticate_merchant(LoginIn(email=email,password=changed),request,db)
            prior=HTTPAuthorizationCredentials(scheme='Bearer',credentials=logged['access_token'])
            assert security.merchant_actor(prior,db).merchant_id==merchant_id
        with Session(engine) as db:
            recovery.forgot(recovery.RecoveryRequest(email=email),request,db)
        with Session(engine) as db:
            assert recovery.confirm(recovery.RecoveryConfirm(token=tokens[-1],new_password=latest),db)['login_available']
        with Session(engine) as db:
            with pytest.raises(HTTPException) as err:security.merchant_actor(prior,db)
            assert err.value.status_code==401
        with Session(engine) as db:
            assert login_security.authenticate_merchant(LoginIn(email=email,password=latest),request,db)['access_token']
    finally:engine.dispose()

def test_one_core_subscription_change_route_and_explicit_modes(monkeypatch):
    from app.react_app import billing
    routes=[route for route in billing.router.routes if route.path.endswith('/change-plan') and 'POST' in route.methods]
    assert len(routes)==1 and routes[0].endpoint is billing.change_plan
    stripe=Mock(side_effect=AssertionError('Must not contact Stripe in invalid environment'))
    monkeypatch.setattr(billing,'stripe_sdk',stripe)
    monkeypatch.setattr(billing,'stage_catalog_ready',lambda _:True)
    monkeypatch.setattr(billing,'live_mode',lambda:True)
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','false')
    with pytest.raises(HTTPException) as error:billing.change_plan({'plan':'pro'},identity=None,db=None)
    assert error.value.status_code==503
    stripe.assert_not_called()

def test_business_billing_rejects_conflicting_environment_flags(monkeypatch):
    from business import billing
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    assert not billing.sandbox()
    with pytest.raises(HTTPException) as err:billing.client(require_enabled=False)
    assert err.value.status_code==503

def test_business_release_health_matches_api_version():
    from business.main import app,health,BUSINESS_RELEASE
    assert health()['version']==app.version==BUSINESS_RELEASE
