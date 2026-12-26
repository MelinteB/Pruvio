from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from app.react_app import billing


@pytest.mark.parametrize('remote_status,latest,expected', [
    ('active','in_1','active'), ('past_due','in_2','active'),
    ('past_due','in_1','past_due'), ('canceled','in_1','active'),
])
def test_failure_uses_current_subscription(remote_status, latest, expected):
    db, stripe = MagicMock(), MagicMock()
    row = SimpleNamespace(customer_id='cus_1', status='active')
    db.query.return_value.filter_by.return_value.with_for_update.return_value.first.return_value = row
    stripe.v1.subscriptions.retrieve.return_value = {
        'status':remote_status,'latest_invoice':latest,'customer':'cus_1'}
    invoice = {'id':'in_1','subscription':'sub_1','customer':'cus_1'}
    billing._on_event(db, {'type':'invoice.payment_failed','data':{'object':invoice}}, stripe)
    assert row.status == expected


@pytest.mark.parametrize('staging,production,mode,allowed', [
    ('true','false','test',True), ('false','true','live',True),
    ('true','false','live',False), ('false','true','test',False),
    ('true','true','live',False),
])
def test_reporting_environment(monkeypatch, staging, production, mode, allowed):
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING', staging)
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', production)
    monkeypatch.setenv('PRUVS_STRIPE_MODE', mode)
    if allowed:
        assert billing.admin_subscription_acquisitions(db=MagicMock())['rows'] == []
    else:
        with pytest.raises(HTTPException) as exc:
            billing.admin_subscription_acquisitions(db=MagicMock())
        assert exc.value.status_code == 503


def test_live_catalog_requires_live_price_and_product():
    from app.react_app.staging_stripe_catalog import verify_price
    stripe = MagicMock()
    price = {'id':'price_core','active':True,'livemode':True,'type':'recurring',
             'currency':'ron','unit_amount':1999,'tax_behavior':'inclusive',
             'recurring':{'interval':'month','interval_count':1},
             'product':{'id':'prod_core','active':True,'livemode':True,
                        'metadata':{'pruvs_app':'core','pruvs_plan':'plus'}}}
    stripe.v1.prices.retrieve.return_value = price
    assert verify_price(stripe,'price_core','core','plus',1999,live=True) == 'prod_core'
    for obj in (price, price['product']):
        obj['livemode'] = False
        with pytest.raises(ValueError):
            verify_price(stripe,'price_core','core','plus',1999,live=True)
        obj['livemode'] = True

@pytest.fixture
def verification(monkeypatch):
    from datetime import datetime
    import time
    end=int(time.time())+86400
    row=SimpleNamespace(subscription_id='sub_one',customer_id='cus_one',price_id='price_one',plan='plus',
        status='active',cancel_at_period_end=False,current_period_end=datetime.utcfromtimestamp(end))
    invoice=dict(id='in_one',status='paid',livemode=False,amount_remaining=0,customer='cus_one',
        parent={'subscription_details':{'subscription':'sub_one'}})
    sub=dict(id='sub_one',customer='cus_one',livemode=False,status='active',collection_method='charge_automatically',
        latest_invoice=invoice,items={'data':[dict(quantity=1,current_period_end=end,price={'id':'price_one',
        'currency':'ron','unit_amount':1999,'recurring':{'interval':'month','interval_count':1}})]})
    db,client=MagicMock(),MagicMock()
    db.get.return_value=row
    for func in ('enabled','changes_enabled','stage_catalog_ready'):
        monkeypatch.setattr(billing,func,lambda *args:True)
    monkeypatch.setattr(billing,'live_mode',lambda:False)
    monkeypatch.setattr(billing,'stripe_sdk',lambda **kwargs:client)
    retrieve=client.v1.subscriptions.retrieve
    retrieve.return_value=sub
    yield SimpleNamespace(row=row,sub=sub,invoice=invoice,retrieve=retrieve,check=lambda:billing.billing_snapshot(db,1))
    db.commit.assert_not_called()
    client.v1.prices.retrieve.assert_not_called()
    client.v1.checkout.sessions.create.assert_not_called()
    client.v1.subscriptions.update.assert_not_called()
    client.v1.invoices.pay.assert_not_called()


def test_subscription_recovers_after_timeout(verification):
    v=verification
    sdk=MagicMock()
    sdk.to_dict.return_value=v.sub
    v.retrieve.side_effect=[TimeoutError(),sdk]
    state=v.check()
    assert state['verification_status']=='verified' and state['can_change_plan']
    assert state['current_price']['price_minor']==1999
    assert v.retrieve.call_count==2
    v.retrieve.assert_called_with('sub_one',{'expand':['latest_invoice']})


def test_failed_checks_are_bounded(verification):
    verification.retrieve.side_effect=TimeoutError()
    state=verification.check()
    assert state['verification_status']=='unavailable' and not state['can_change_plan']
    assert verification.retrieve.call_count==2


@pytest.mark.parametrize('target,key,value,expected',[
    ('sub','customer','cus_other','review'),('sub','livemode',True,'review'),
    ('sub','cancel_at_period_end',True,'restricted'),('sub','pending_update',{'pending':True},'restricted'),
    ('invoice','livemode',True,'review'),('invoice','customer','cus_other','review'),
    ('invoice','subscription','sub_other','review'),('invoice','status','open','payment_required'),
    ('invoice','paid_out_of_band',True,'review'),('invoice','amount_remaining',1,'review'),
    ('row','status','past_due','reconcile'),('row','price_id','old_price','reconcile')])
def test_subscription_checks_never_bypass_eligibility(verification,target,key,value,expected):
    if target=='row':
        setattr(verification.row,key,value)
    else:
        getattr(verification,target)[key]=value
    state=verification.check()
    assert state['verification_status']==expected and not state['can_change_plan']
    assert verification.retrieve.call_count==1


def test_free_account_skips_stripe(verification):
    verification.row.subscription_id=None
    state=verification.check()
    assert state['verification_status']=='not_required'
    verification.retrieve.assert_not_called()


@pytest.mark.parametrize('status,plan,expected,fields',[
    ('stripe_paid','plus','verified',[]),
    ('stripe_paid','business','mismatch',['plan']),
    ('admin_assigned','business','override',[]),
    ('expired','plus','mismatch',['access']),
])
def test_admin_check_compares_access_without_writes(verification,status,plan,expected,fields):
    db=MagicMock()
    row=verification.row
    access=SimpleNamespace(status=status,plan=plan,expires_at=row.current_period_end)
    db.get.side_effect=lambda model,key: row if model is billing.PruvsStripeAccount else access
    result=billing.check_subscription(1,db=db)
    assert result['state']==expected and result['differences']==fields
    assert set(result)=={'state','differences','checked_at'}
    if status=='stripe_paid':
        access.expires_at=None
        assert 'expiry' in billing.check_subscription(1,db=db)['differences']
    db.commit.assert_not_called()
    db.add.assert_not_called()


def test_admin_check_has_admin_dependency_and_redacts_invoice(verification):
    from inspect import signature
    assert signature(billing.check_subscription).parameters['identity'].default.dependency is billing.admin
    db=MagicMock()
    db.get.return_value=verification.row
    verification.invoice.update(status='open',hosted_invoice_url='https://invoice.stripe.com/i/private')
    result=billing.check_subscription(1,db=db)
    assert result['state']=='payment_required'
    assert set(result)=={'state','differences','checked_at'}
    verification.sub['customer']='cus_other'
    assert billing.check_subscription(1,db=db)['state']=='review'
    db.get.return_value=None
    with pytest.raises(HTTPException) as exc:
        billing.check_subscription(1,db=db)
    assert exc.value.status_code==404


def test_quota_copy_preserves_admin_and_custom_terms():
    from app.react_app.plan_catalog import DEFAULTS, RO_DESCRIPTIONS, member_plan_copy
    row=dict(DEFAULTS['plus'], description_ro=RO_DESCRIPTIONS['plus'],interval='month',interval_count=1)
    assert member_plan_copy({'plus':row})['plus']==row
    row['ocr_allowance']=12
    plan=member_plan_copy({'plus':row})['plus']
    assert plan['ocr_allowance']==12 and '15' not in plan['description_ro']+plan['description']
    assert '15' in row['description_ro']
    row['description_ro']='Plan personalizat'
    assert member_plan_copy({'plus':row})['plus']['description_ro']=='Plan personalizat'


def test_synthetic_printed_receipts_exact_cent_balance():
    from app.services.receipt_checks import checked_rows
    for i in range(1,101):
        # Known totals in bani. Mix weighted produce, two deposits and a discount.
        weight=100+i*3
        price=999+2*i
        line=(weight*price+500)//1000
        items=[dict(name='Mere',quantity=f'0,{weight:03}',unit_price=f'{price/100:.2f}',printed=line),
               dict(name='Garanție',quantity='2',unit_price='0,50',printed=100),
               dict(name='Reducere',quantity='1',unit_price='0,25',kind='discount',printed=-25)]
        assert checked_rows(items,(line+75)/100,'RON')
        assert not checked_rows(items,(line+76)/100,'RON')
        items[0]['printed']+=1
        assert not checked_rows(items,(line+76)/100,'RON')


@pytest.mark.parametrize('target',[
    '/api/v1/receipts/123/private', '/api/v1/auth/callback?code=private',
    '/join/private', '/business/v1/session/private', '/health?query=private'])
def test_private_server_access_logs(target):
    from app.access_privacy import PrivateAccess
    import logging
    record=logging.LogRecord('uvicorn.access',20,'',1,'%s - "%s %s HTTP/%s" %d',
                             ('client-private','GET',target,'1.1',200),None)
    assert PrivateAccess().filter(record)
    assert 'private' not in record.getMessage() and '200' in record.getMessage()
    if target.startswith('/health'):
        assert 'GET /health HTTP' in record.getMessage()


def test_private_socket_invite_and_plain_startup_logs():
    import logging
    from app.access_privacy import PrivateAccess
    record=logging.LogRecord('uvicorn.error',20,'',1,'%s - "WebSocket %s" [accepted]',
                             ('client-private','/api/v1/live/private'),None)
    assert PrivateAccess().filter(record)
    assert 'private' not in record.getMessage()
    plain=logging.LogRecord('uvicorn.error',20,'',1,'Ready %s',('now',),None)
    assert PrivateAccess().filter(plain) and plain.getMessage()=='Ready now'


def test_service_window_limits_retention_and_does_not_store_paths():
    from app.service_window import Window
    now=[0.0]
    window=Window(clock=lambda:now[0],limit=20)
    window.record('/api/v1/admin/service-window',200,100)
    window.record('/api/v1/live/private',200,9999)
    for i in range(1,21):
        window.record('/api/v1/receipts/123/private',200,i)
    window.record('/api/v1/receipts/upload',503,2000,True)
    window.record('/api/v1/receipts/upload/',400,100)
    data=window.snapshot()
    assert data['api']==dict(requests=20,successes=20,errors=0,refused=0,p95_ms=19)
    assert data['uploads']==dict(requests=2,successes=0,errors=1,refused=1,p95_ms=None)
    assert 'private' not in repr(window.samples)
    now[0]=901
    assert window.snapshot()['api']['requests']==0
    assert window.snapshot()['uploads']['requests']==0


def test_performance_window_route_is_admin_only():
    import ast
    from pathlib import Path
    tree=ast.parse((Path(__file__).resolve().parents[1]/'app/react_app/api.py').read_text(encoding='utf-8'))
    route=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='service_metrics')
    assert ast.unparse(route.args.defaults[0])=='Depends(admin)'
    assert route.decorator_list[0].args[0].value=='/admin/service-window'


def test_beta_denies_uninvited_before_registration_writes(monkeypatch):
    from app.services import onboarding_otp_service as otp
    monkeypatch.setenv('PRUVS_BETA_MODE','paused')
    db=MagicMock()
    with pytest.raises(ValueError,match='beta'):
        otp.create_or_update_registration_user(db,phone_number='+40712345678',display_name='Sample',
            email='tester@example.com',accepted_privacy=True,accepted_terms=True)
    for purpose in ('registration','passkey_registration'):
        with pytest.raises(ValueError,match='beta'):
            otp.create_verification_code(db,MagicMock(),'email','tester@example.com',purpose)
        with pytest.raises(ValueError,match='beta'):
            otp.verify_code(db,destination_type='email',destination='tester@example.com',code='000000',purpose=purpose)
    assert not db.mock_calls
    with pytest.raises(ValueError,match='this sign-in screen'):
        otp.verify_code(db,destination_type='email',destination='tester@example.com',code='000000',purpose='login')
