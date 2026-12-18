"""Isolated Stripe v1 billing contract tests. No network or provider credentials."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
import time

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.react_session import ReactChallenge
from app.react_app import billing, plan_change


@pytest.fixture
def scenario():
    engine=create_engine('sqlite://')
    ReactChallenge.__table__.create(engine)
    end=int(time.time())+14*86400
    row=SimpleNamespace(user_id=12,price_id='price_plus',customer_id='cus_test',subscription_id='sub_test',
                        current_period_end=datetime.utcfromtimestamp(end),plan='plus')
    item={'id':'si_1','price':{'id':row.price_id,'currency':'ron','recurring':{'interval':'month'}},
          'quantity':1,'current_period_end':end}
    sub={'id':row.subscription_id,'livemode':True,'status':'active','customer':row.customer_id,
         'items':{'data':[item]},'collection_method':'charge_automatically','latest_invoice':'in_first'}
    offer={'key':'business','stripe_price_id':'price_pro','price_minor':3999,
           'currency':'ron','interval':'month','interval_count':1}
    stripe=Mock()
    stripe.v1.invoices.list.return_value={'data':[]}
    def line(price,amount):
        return {'amount':amount,'pricing':{'price_details':{'price':price}},
                'parent':{'subscription_item_details':{'proration':True}}}
    invoice={'customer':row.customer_id,'livemode':True,'currency':'ron','amount_due':1000,
             'lines':{'data':[line('price_plus',-1000),line('price_pro',2000)]}}
    stripe.v1.invoices.create_preview.return_value=invoice
    stripe.v1.subscriptions.update.return_value={**sub,'latest_invoice':{**invoice,'id':'in_new',
        'status':'open','hosted_invoice_url':'https://invoice.stripe.com/i/secure'}}
    with Session(engine) as db:
        def change(**body):
            return plan_change.prepare(stripe,row,sub,offer,True,db,body)
        yield SimpleNamespace(**locals())


def test_live_upgrade_quote_and_retry_pin_amount_and_time(scenario):
    f=scenario
    preview=f.change()['preview']
    assert preview['due_minor']==1000 and preview['renewal_minor']==3999
    assert preview['credit_minor']==-1000 and preview['charge_minor']==2000
    f.stripe.v1.subscriptions.update.assert_not_called()
    original=f.stripe.v1.invoices.create_preview.call_args.args[0]['subscription_details']
    for _ in range(2):
        result=f.change(confirm=True,quote_id=preview['quote_id'],due_minor=1)
        assert result=={'activation':'after_verified_payment','url':'https://invoice.stripe.com/i/secure'}
        assert f.row.plan=='plus'
    first,second=f.stripe.v1.subscriptions.update.call_args_list
    assert first==second and first.args[2]['idempotency_key'].startswith('pruvs-core-upgrade-')
    assert first.args[1]=={**original,'payment_behavior':'pending_if_incomplete','expand':['latest_invoice']}
    assert original['proration_behavior']=='always_invoice' and original['items'][0]['id']=='si_1'


@pytest.mark.parametrize('case',['amount','customer','mode','pending','invoice','expiry','cancel','period','replaced','account','currency'])
def test_change_invalidates_stale_confirmation(scenario,case):
    f=scenario
    preview=f.change()['preview']
    if case=='amount':f.invoice['amount_due']+=1
    if case=='customer':f.sub['customer']='different'
    if case=='mode':f.sub['livemode']=False
    if case=='pending':f.sub['pending_update']={'expires_at':100}
    if case=='invoice':f.stripe.v1.invoices.list.return_value={'data':[{'id':'open'}]}
    if case=='expiry':
        f.db.query(ReactChallenge).update({'expires_at':datetime.utcnow()-timedelta(seconds=1)})
        f.db.commit()
    if case=='cancel':f.sub['cancel_at_period_end']=True
    if case=='period':f.item['current_period_end']+=1
    if case=='replaced':f.change()
    if case=='account':f.row.user_id+=1
    if case=='currency':f.offer['currency']='eur'
    with pytest.raises(HTTPException) as err:f.change(confirm=True,quote_id=preview['quote_id'])
    assert err.value.status_code==409
    f.stripe.v1.subscriptions.update.assert_not_called()


def test_downgrade_quote_never_charges_and_consent_is_bound(scenario,monkeypatch):
    f=scenario
    f.row.plan='business'
    f.offer.update(key='plus',stripe_price_id='price_plus_new',price_minor=1999)
    quote=f.change()['preview']
    assert quote['due_minor']==0 and quote['renewal_at']==f.end
    with pytest.raises(HTTPException):f.change(confirm=True,quote_id=quote['quote_id'])
    f.stripe.v1.subscription_schedules.create.assert_not_called()
    schedule=Mock(return_value={'scheduled':True})
    monkeypatch.setattr(plan_change,'schedule_downgrade',schedule)
    for _ in range(2):
        assert f.change(confirm=True,confirm_downgrade=True,quote_id=quote['quote_id'])['scheduled']
    assert schedule.call_args_list[0]==schedule.call_args_list[1]
    f.stripe.v1.invoices.create_preview.assert_not_called()
    f.stripe.v1.subscriptions.update.assert_not_called()


@pytest.mark.parametrize('live,stage,production,expected',[(True,False,True,True),(False,True,False,True),
     (True,True,False,False),(False,False,True,False),(True,True,True,False)])
def test_plan_change_environment(monkeypatch,live,stage,production,expected):
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING',str(stage))
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION',str(production))
    monkeypatch.setenv('PRUVS_STRIPE_MODE','live' if live else 'test')
    monkeypatch.setattr(billing,'stage_catalog_ready',lambda _:True)
    assert billing.changes_enabled() is expected


def test_live_payment_portal_excludes_unsafe_plan_edits(monkeypatch):
    monkeypatch.setenv('PRUVS_STRIPE_MODE','live')
    monkeypatch.setenv('CORE_STRIPE_PORTAL_CONFIG_ID','bpc_default')
    api=Mock()
    configurations=api.v1.billing_portal.configurations
    features={'payment_method_update':{'enabled':True},'subscription_update':{'enabled':False},
              'subscription_cancel':{'enabled':True,'mode':'at_period_end'}}
    core={'id':'bpc_core','name':'Pruvs Core RON','active':True,'livemode':True,'features':features}
    unsafe={**core,'id':'bpc_default','features':{**features,'subscription_update':{'enabled':True}}}
    configurations.retrieve.return_value=unsafe
    configurations.list.return_value={'has_more':False,'data':[unsafe,core]}
    assert billing.payment_portal_id(api)=='bpc_core'
    configurations.list.return_value={'has_more':False,'data':[unsafe]}
    with pytest.raises(ValueError):billing.payment_portal_id(api)
