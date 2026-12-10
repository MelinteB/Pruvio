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
