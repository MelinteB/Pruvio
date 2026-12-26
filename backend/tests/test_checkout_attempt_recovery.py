from datetime import datetime, timedelta
from unittest.mock import MagicMock
from copy import deepcopy

import pytest
import stripe
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.database import Base
from app.models.user import User
from app.models.pruvs_billing import PruvsCheckoutAttempt, PruvsStripeCheckout
from app.react_app.checkout_attempt import start_or_resume


@pytest.fixture
def checkout(tmp_path):
    import importlib
    import pkgutil
    import app.models
    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module('app.models.' + module.name)
    engine = create_engine('sqlite:///' + str(tmp_path/'checkout.db'))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=1,phone_number='+40710000001',username='fixture',name='Fixture'))
        db.commit()
        yield db, MagicMock(), {'client_reference_id':'1','metadata':{'pruvs_plan':'plus'},
                                'locale':'ro','line_items':[{'price':'price_1'}]}
    engine.dispose()


def test_retry_recovers_original_parameters_and_open_session(checkout):
    db, provider, params = checkout
    sessions = provider.v1.checkout.sessions
    remote = {}
    def create(payload, options):
        key = options['idempotency_key']
        if key not in remote:
            remote[key] = stripe.StripeObject.construct_from({
                'id':'cs_1','status':'open','livemode':False,'client_reference_id':'1',
                'url':'https://checkout.stripe.com/example','metadata':payload['metadata']},'test')
            raise TimeoutError()
        return remote[key]
    sessions.create.side_effect = create
    sessions.retrieve.side_effect = lambda sid: next(iter(remote.values()))
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,deepcopy(params),'test')
    assert exc.value.status_code == 502
    db.close()
    attempt = db.get(PruvsCheckoutAttempt,1)
    attempt.created_at -= timedelta(minutes=45)
    db.commit()
    params['locale'] = 'en'
    result = start_or_resume(db,provider,1,params,'test')
    assert result['session_id']=='cs_1'
    assert sessions.create.call_args_list[0] == sessions.create.call_args_list[1]
    assert db.query(PruvsStripeCheckout).count()==1
    assert start_or_resume(db,provider,1,params,'test') == result
    assert sessions.create.call_count==2
    params['line_items'][0]['price']='price_2'
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,params,'test')
    assert exc.value.status_code==409
    assert len(remote)==1


def test_old_unknown_attempt_reconciles_without_replaying_key(checkout):
    import json
    db, provider, params = checkout
    params['metadata']['pruvs_attempt']='original'
    db.add(PruvsCheckoutAttempt(user_id=1,attempt_key='original',mode='test',
        request_json=json.dumps(params),created_at=datetime.utcnow()-timedelta(days=2)))
    db.commit()
    session={'id':'cs_old','status':'complete','subscription':'sub_1','livemode':False,
             'client_reference_id':'1','metadata':params['metadata']}
    provider.v1.checkout.sessions.list.return_value.auto_paging_iter.return_value=[session]
    provider.v1.subscriptions.retrieve.return_value={'status':'active'}
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,params,'test')
    assert exc.value.status_code==409
    provider.v1.checkout.sessions.create.assert_not_called()


def test_pre_migration_open_checkout_remains_reusable(checkout):
    db, provider, params = checkout
    db.add(PruvsStripeCheckout(user_id=1,session_id='legacy',plan='plus',price_id='price_1',
                              created_at=datetime.utcnow()-timedelta(hours=12)))
    db.commit()
    provider.v1.checkout.sessions.retrieve.return_value={'id':'legacy','status':'open',
                                                        'url':'https://checkout.stripe.com/example'}
    assert start_or_resume(db,provider,1,params,'test')['session_id']=='legacy'
    provider.v1.checkout.sessions.create.assert_not_called()


def test_uncertain_old_attempt_never_creates_a_second_checkout(checkout):
    import json
    db, provider, params = checkout
    db.add(PruvsCheckoutAttempt(user_id=1,attempt_key='unknown',mode='test',
        request_json=json.dumps(params),created_at=datetime.utcnow()-timedelta(days=2)))
    db.commit()
    provider.v1.checkout.sessions.list.return_value.auto_paging_iter.return_value=[]
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,params,'test')
    assert exc.value.status_code==409
    provider.v1.checkout.sessions.create.assert_not_called()
    assert db.get(PruvsCheckoutAttempt,1).attempt_key=='unknown'


@pytest.fixture
def recovery(checkout, monkeypatch):
    import json
    from types import SimpleNamespace
    from app.react_app import billing
    db, provider, params=checkout
    monkeypatch.setattr(billing,'stripe_sdk',lambda **kw:provider)
    monkeypatch.setattr(billing,'live_mode',lambda:False)
    params['metadata'].update(pruvs_attempt='saved',pruvs_app='core',pruvs_user_id='1')
    db.add(PruvsCheckoutAttempt(user_id=1,attempt_key='saved',mode='test',session_id='cs_1',
        request_json=json.dumps(params)))
    db.commit()
    session=dict(id='cs_1',metadata=params['metadata'],status='complete',subscription='sub_1',
                 customer='cus_1',mode='subscription',client_reference_id='1',livemode=False)
    sub=dict(id='sub_1',customer='cus_1',status='active',livemode=False,latest_invoice='in_1',
             metadata=params['metadata'],items={'data':[{'price':'price_1','quantity':1,
             'current_period_start':1800000000,'current_period_end':1802592000}]})
    invoice=dict(id='in_1',customer='cus_1',subscription='sub_1',livemode=False,status='paid',
                 amount_paid=1999,amount_remaining=0,currency='ron')
    api=provider.v1
    api.checkout.sessions.retrieve.return_value=session
    api.checkout.sessions.list.return_value={'data':[session]}
    api.subscriptions.retrieve.return_value=sub
    api.invoices.retrieve.return_value=invoice
    yield SimpleNamespace(db=db,api=api,session=session,sub=sub,invoice=invoice,
        check=lambda:billing.recover_payment(identity=(SimpleNamespace(id=1),None),db=db))
    api.checkout.sessions.create.assert_not_called()
    api.subscriptions.update.assert_not_called()
    api.invoices.pay.assert_not_called()


def test_verified_recovery_and_delayed_webhook_keep_one_allowance_period(recovery):
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeAccount
    from app.models.pruvs_commerce import DemoSubscription
    r=recovery
    assert r.check()=={'state':'verified'}
    row=r.db.get(PruvsStripeAccount,1)
    paid=row.paid_at
    current=r.db.get(DemoSubscription,1)
    start=current.activated_at
    assert current.plan=='plus' and current.status=='stripe_paid'
    assert r.check()=={'state':'verified'}
    billing._on_event(r.db,{'type':'invoice.paid','data':{'object':r.invoice}},MagicMock(v1=r.api))
    r.db.commit()
    assert row.paid_at==paid and current.activated_at==start
    assert r.db.query(PruvsStripeCheckout).count()==1
    assert r.db.query(DemoSubscription).count()==1


@pytest.mark.parametrize('where,key,value',[
    ('session','client_reference_id','9'), ('session','livemode',True),
    ('sub','customer','cus_other'), ('sub','id','sub_other'), ('sub','pending_update',{'pending':True}),
    ('invoice','customer','cus_other'),('invoice','livemode',True),('invoice','subscription','sub_other'),
    ('invoice','id','in_old'),('invoice','paid_out_of_band',True),('invoice','amount_remaining',1),
    ('invoice','amount_paid',0),('invoice','status','void')])
def test_unverified_payment_cannot_activate_a_plan(recovery,where,key,value):
    from app.models.pruvs_commerce import DemoSubscription
    getattr(recovery,where)[key]=value
    assert recovery.check()['state'] in ('review','pending')
    assert recovery.db.get(DemoSubscription,1) is None


def test_resume_open_checkout_or_existing_invoice(recovery):
    r=recovery
    url='https://checkout.stripe.com/c/pay/abc'
    r.session.update(status='open',url=url)
    assert r.check()==dict(state='open',url=url)
    r.session.update(status='complete')
    url='https://invoice.stripe.com/i/abc'
    r.invoice.update(status='open',amount_remaining=1999,attempted=True,hosted_invoice_url=url)
    intent = dict(customer=r.invoice['customer'],livemode=False,currency='ron',status='requires_payment_method')
    r.invoice.update(currency='ron',payments={'data':[{'status':'open','payment':{'payment_intent':intent}}]})
    assert r.check()==dict(state='invoice',url=url)
    r.invoice['hosted_invoice_url']='https://invoice.stripe.com.invalid/'
    with pytest.raises(HTTPException) as exc:
        r.check()
    assert exc.value.status_code==503



def test_repeated_signed_event_is_processed_once(recovery, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeEvent
    r=recovery
    event={'id':'evt_repeat','livemode':False,'type':'invoice.paid','data':{'object':r.invoice}}
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    monkeypatch.setattr(stripe.Webhook,'construct_event',lambda *args:event)
    request=MagicMock()
    request.body=AsyncMock(return_value=b'fixture')
    monkeypatch.setattr(billing,'send_invoice_notice',MagicMock())
    assert asyncio.run(billing.webhook(request,r.db))=={'received':True}
    assert asyncio.run(billing.webhook(request,r.db))=={'received':True,'duplicate':True}
    assert r.db.query(PruvsStripeEvent).count()==1
    assert r.api.subscriptions.retrieve.call_count==1


def test_old_failed_invoice_does_not_replace_verified_status(recovery):
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeAccount
    r=recovery
    assert r.check()['state']=='verified'
    stale=dict(r.invoice,id='in_old',status='open')
    billing._on_event(r.db,{'type':'invoice.payment_failed','data':{'object':stale}},MagicMock(v1=r.api))
    r.db.commit()
    assert r.db.get(PruvsStripeAccount,1).status=='active'



@pytest.fixture
def switching(checkout):
    db, provider, params = checkout
    api = provider.v1.checkout.sessions
    remote = {}
    def create(payload, options):
        assert not any(s['status']=='open' for s in remote.values())
        sid = 'cs_' + str(len(remote)+1)
        remote[sid] = dict(id=sid, mode='subscription', status='open', payment_status='unpaid',
            livemode=False, client_reference_id='1', metadata=deepcopy(payload['metadata']),
            url='https://checkout.stripe.com/c/pay/'+sid)
        return remote[sid]
    def expire(sid):
        remote[sid]['status']='expired'
        return remote[sid]
    api.create.side_effect=create
    api.retrieve.side_effect=remote.__getitem__
    api.expire.side_effect=expire
    def choose(plan):
        payload=deepcopy(params)
        payload['metadata'].update(pruvs_user_id='1',pruvs_app='core',pruvs_plan=plan)
        payload['line_items'][0]['price']='price_'+plan
        return start_or_resume(db,provider,1,payload,'test')['session_id']
    assert choose('business')=='cs_1'
    return db, api, remote, choose


@pytest.mark.parametrize('legacy',[True,False])
def test_cancel_pro_then_choose_plus(switching,legacy):
    db,api,remote,choose=switching
    if legacy:
        db.delete(db.get(PruvsCheckoutAttempt,1))
        db.commit()
    assert choose('business')=='cs_1'
    api.expire.assert_not_called()
    assert choose('plus')=='cs_2'
    assert choose('plus')=='cs_2'
    api.expire.assert_called_once_with('cs_1')
    assert api.create.call_count==2
    assert remote['cs_1']['status']=='expired'
    assert db.get(PruvsCheckoutAttempt,1).session_id=='cs_2'
    assert choose('business')=='cs_3'
    assert api.create.call_count==3


@pytest.mark.parametrize('change',[
    {'payment_status':'paid'}, {'subscription':'sub_paid'}, {'mode':'payment'},
    {'client_reference_id':'2'}, {'livemode':True}, {'status':'complete'}])
def test_switch_never_expires_paid_or_unrelated_checkout(switching,change):
    db,api,remote,choose=switching
    remote['cs_1'].update(change)
    with pytest.raises(HTTPException):
        choose('plus')
    api.expire.assert_not_called()
    assert api.create.call_count==1


@pytest.mark.parametrize('outcome',['complete','timeout','wrong_id'])
def test_switch_requires_confirmed_expiry(switching,outcome):
    db,api,remote,choose=switching
    def race(sid):
        if outcome=='timeout':
            remote[sid]['status']='expired'
            raise TimeoutError()
        if outcome=='complete':
            return dict(remote[sid],status='complete',payment_status='paid')
        return dict(remote[sid],id='cs_other',status='expired')
    api.expire.side_effect=race
    with pytest.raises(HTTPException):
        choose('plus')
    assert api.create.call_count==1
    db.rollback()
    assert db.get(PruvsCheckoutAttempt,1).session_id=='cs_1'
    if outcome=='timeout':
        assert choose('plus')=='cs_2'
        assert api.create.call_count==2


def test_admin_access_filter_scans_before_pagination_without_stripe(checkout, monkeypatch):
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeAccount
    from app.models.pruvs_commerce import DemoSubscription
    db, _, _ = checkout
    client = MagicMock()
    monkeypatch.setattr(billing,'stripe_sdk',client)
    now = datetime.utcnow()
    end = now + timedelta(days=14)
    for uid in range(1,10):
        if uid > 1:
            db.add(User(id=uid, phone_number='+4071000000'+str(uid), username='member'+str(uid),name='Member '+str(uid)))
        db.add(PruvsStripeAccount(user_id=uid, subscription_id='sub_'+str(uid),
               plan='plus', status='past_due' if uid==7 else 'active',
               paid_at=None if uid==8 else now, updated_at=now,
               current_period_end=now-timedelta(days=1) if uid==9 else end))
        if uid<=5:
            db.add(DemoSubscription(user_id=uid,plan='business' if uid in (2,4,5) else 'plus',
                   status='admin_assigned' if uid==5 else 'stripe_paid',
                   expires_at=None if uid in (3,4) else end))
    db.commit()
    def read(**kwargs):
        args=dict(focus='discrepancies',offset=0,limit=25,status='',q='',db=db)
        return billing.admin_subscriptions(**{**args,**kwargs})
    result=read()
    assert result['summary']['discrepancies']==result['total']==4
    assert {row['user_id']:row['local_differences'] for row in result['rows']}=={
        2:['plan'],3:['expiry'],4:['plan','expiry'],6:['access']}
    assert read(offset=2,limit=1)['rows'][0]['user_id']==4
    assert read(q='Member 6')['total']==1
    assert read(plan='business')['total']==0
    assert read(focus='attention')['total']==1
    assert read(focus='')['total']==9
    client.assert_not_called()


def test_unpaid_renewal_blocks_new_checkout_and_recovers_once(recovery):
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeAccount
    from app.models.pruvs_commerce import DemoSubscription
    r=recovery
    assert r.check()['state']=='verified'
    r.sub.update(status='unpaid',latest_invoice='in_2')
    provider=MagicMock(v1=r.api)
    billing._on_event(r.db,{'type':'customer.subscription.updated','data':{'object':r.sub}},provider)
    r.db.commit()
    assert r.db.get(PruvsStripeAccount,1).status=='unpaid'
    assert r.db.get(DemoSubscription,1).plan=='free'
    r.sub.update(status='active')
    r.invoice.update(id='in_2')
    item=r.sub['items']['data'][0]
    item.update(current_period_start=1802592000,current_period_end=1805011200)
    assert r.check()['state']=='verified'
    assert r.db.get(DemoSubscription,1).plan=='plus'
    assert r.db.get(PruvsStripeAccount,1).status=='active'
    assert r.db.query(PruvsStripeCheckout).count()==1


@pytest.mark.parametrize('bad', [
    {'customer':'cus_unrelated'}, {'customer':None}, {'amount_remaining':1},
    {'livemode':True}, {'paid_out_of_band':True}, {'id':'in_older'}])
def test_bad_paid_event_does_not_grant_access(recovery,bad):
    from app.react_app import billing
    from app.models.pruvs_commerce import DemoSubscription
    r=recovery
    event={'type':'invoice.paid','data':{'object':dict(r.invoice,**bad)}}
    billing._on_event(r.db,event,MagicMock(v1=r.api))
    assert r.db.get(DemoSubscription,1) is None


def test_delayed_paid_event_cannot_shorten_renewal(recovery):
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeAccount
    r=recovery
    assert r.check()['state']=='verified'
    end=r.db.get(PruvsStripeAccount,1).current_period_end
    r.sub['items']['data'][0]['current_period_end']-=86400
    billing._on_event(r.db,{'type':'invoice.paid','data':{'object':r.invoice}},MagicMock(v1=r.api))
    r.db.commit()
    assert r.db.get(PruvsStripeAccount,1).current_period_end==end


def test_signature_validation_and_event_replay_with_stripe_sdk(recovery,monkeypatch):
    import asyncio, time, json, hmac, hashlib
    from unittest.mock import AsyncMock
    from app.react_app import billing
    from app.models.pruvs_billing import PruvsStripeEvent
    r=recovery
    secret='whsec_local_fixture_only'
    monkeypatch.setattr(billing,'webhook_secret',lambda:secret)
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    monkeypatch.setattr(billing,'send_invoice_notice',MagicMock())
    body=json.dumps({'id':'evt_local','object':'event','type':'invoice.paid','livemode':False,
                     'data':{'object':dict(r.invoice,object='invoice')}}).encode()
    timestamp=str(int(time.time()))
    sig=hmac.new(secret.encode(),timestamp.encode()+b'.'+body,hashlib.sha256).hexdigest()
    request=MagicMock()
    request.headers={'stripe-signature':'t='+timestamp+',v1='+sig}
    request.body=AsyncMock(return_value=body)
    assert asyncio.run(billing.webhook(request,r.db))=={'received':True}
    assert asyncio.run(billing.webhook(request,r.db))=={'received':True,'duplicate':True}
    assert r.db.query(PruvsStripeEvent).count()==1
    assert r.api.subscriptions.retrieve.call_count==1


def test_account_recovery_invalidates_old_sessions_and_pending_enrollment_only_for_owner(checkout):
    from app.models.react_session import ReactSession, ReactChallenge
    from app.models.push_notification import PushGrant
    from app.react_app.auth import revoke_user
    db,_,_=checkout
    end=datetime.utcnow()+timedelta(minutes=10)
    purposes=['register','passkey-signup','android-device-enroll','receipt_review','core-plan-change']
    for uid in (1,2):
        db.add(ReactSession(token_hash=str(uid),csrf_hash='fixture',user_id=uid,expires_at=end))
        db.add(PushGrant(token_hash=str(uid),user_id=uid,expires_at=end,active=True))
        for purpose in purposes:
            db.add(ReactChallenge(id=str(uid)+purpose,purpose=purpose,user_id=uid,
                                  challenge='fixture',binding_hash='fixture',expires_at=end))
    db.commit()
    revoke_user(db,1)
    db.commit()
    assert db.get(ReactSession,'1') is None and db.get(ReactSession,'2') is not None
    assert not db.get(PushGrant,'1').active and db.get(PushGrant,'2').active
    assert [r.purpose for r in db.query(ReactChallenge).filter_by(user_id=1)]==['core-plan-change']
    assert db.query(ReactChallenge).filter_by(user_id=2).count()==len(purposes)


def test_invoice_email_retries_same_delivery_without_reissuing(monkeypatch):
    from app.react_app import billing
    from types import SimpleNamespace
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    monkeypatch.setenv('PRUVS_SANDBOX_EMAIL_ENABLED','false')
    monkeypatch.setenv('PRUVS_INVOICE_FROM_EMAIL','sandbox@example.invalid')
    monkeypatch.setenv('RESEND_API_KEY','fixture')
    monkeypatch.delenv('STRIPE_OWNER_EMAIL',raising=False)
    notice=SimpleNamespace(user_id=1,state='pending',attempts=0,email='customer@example.invalid',
                           hosted_invoice_url='https://invoice.stripe.com/i/fixture')
    session=MagicMock()
    session.return_value.__enter__.return_value.get.side_effect=lambda cls,key: (
        notice if cls is billing.PruvsInvoiceEmail else SimpleNamespace(name='Tester'))
    monkeypatch.setattr(billing,'SessionLocal',session)
    post=MagicMock(side_effect=[TimeoutError(),MagicMock()])
    monkeypatch.setattr(billing.requests,'post',post)
    assert not billing.send_invoice_notice('in_test')
    post.assert_not_called()
    monkeypatch.setenv('PRUVS_SANDBOX_EMAIL_ENABLED','true')
    assert not billing.send_invoice_notice('in_test')
    assert notice.state=='error'
    assert billing.send_invoice_notice('in_test')
    assert not billing.send_invoice_notice('in_test')
    assert notice.state=='sent' and notice.attempts==post.call_count==2
    for call in post.call_args_list:
        assert call.kwargs['headers']['Idempotency-Key']=='pruvs-invoice-in_test'
        assert call.kwargs['json']['to']==[notice.email]
        assert notice.hosted_invoice_url in call.kwargs['json']['html']
