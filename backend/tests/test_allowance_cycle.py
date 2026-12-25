"""Subscription-cycle quota checks with an isolated clock and SQLite ledger."""
from datetime import datetime, timedelta
from importlib import import_module
from pkgutil import iter_modules

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.models import __path__ as model_paths
from app.models.pruvs_billing import PruvsStripeAccount
from app.models.pruvs_commerce import DemoSubscription
from app.models.pruvs_usage import PruvsMeteredUse
from app.react_app import commerce, usage

START = datetime(2026, 12, 28, 10, 11, 12)
END = datetime(2027, 1, 28, 10, 11, 12)


@pytest.fixture
def db(monkeypatch, tmp_path):
    for entry in iter_modules(model_paths):
        import_module('app.models.' + entry.name)
    engine = create_engine('sqlite:///' + str(tmp_path / 'cycle.db'))
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(usage, 'SessionLocal', session)
    monkeypatch.setattr(commerce, 'billing_snapshot', lambda *args: {'payment_available':False})
    monkeypatch.setattr(usage, 'datetime', type('Clock', (datetime,), {
        'utcnow': staticmethod(lambda: datetime(2027, 1, 1, 0, 0, 1))}))
    with session() as db:
        db.add(DemoSubscription(user_id=7, status='stripe_paid', plan='plus',
                                activated_at=START, expires_at=END))
        db.add(PruvsStripeAccount(user_id=7, status='active', plan='plus',
                                  current_period_end=END, subscription_id='sub_one'))
        db.commit()
        yield db
    engine.dispose()


def add(db, token, when, resource='ocr', state='completed', method='allowance'):
    db.add(PruvsMeteredUse(user_id=7, token=token, created_at=when,
                           month=usage.month_key(when), resource=resource,
                           state=state, paid_with=method))


@pytest.mark.parametrize('resource,limit_key', [('ocr','ocr_allowance'), ('expense_report','expense_reports')])
def test_calendar_rollover_reservation_and_upgrade(db, resource, limit_key):
    add(db, 'a', START, resource)
    add(db, 'b', datetime(2026, 12, 31, 23, 59, 59), resource, 'reserved')
    add(db, 'c', START - timedelta(microseconds=1), resource)
    add(db, 'd', END, resource)
    add(db, 'e', START, resource, 'cancelled')
    add(db, 'f', START, resource, method='credits')
    db.commit()
    assert usage.used(db, 7, resource) == 2
    assert usage.metered(db, 7, resource) == 2
    assert usage.used(db, 7, resource, month='2026-12') == 3
    summary = commerce.account_snapshot(db, 7)
    assert summary['allowance_period'] == {'basis':'stripe','start':'2026-12-28T10:11:12Z','end':'2027-01-28T10:11:12Z'}
    assert summary['usage'][resource]['used'] == 2
    plans = {'plus': {limit_key: 2}, 'business': {limit_key: 3}}
    with pytest.raises(HTTPException) as exc:
        usage.reserve(7, resource, plans, 'plus')
    assert exc.value.status_code == 402
    db.get(PruvsStripeAccount, 7).plan = 'business'
    db.get(DemoSubscription, 7).plan = 'business'
    db.commit()
    with pytest.raises(HTTPException) as exc:
        usage.reserve(7, resource, plans, 'plus')
    assert exc.value.status_code == 409
    token = usage.reserve(7, resource, plans, 'business')
    assert usage.used(db, 7, resource) == 3
    usage.finish(token, False)
    assert usage.used(db, 7, resource) == 2


def test_past_due_and_paid_renewal_downgrade(db):
    account = db.get(PruvsStripeAccount, 7)
    grant = db.get(DemoSubscription, 7)
    account.status = 'past_due'
    account.plan = grant.plan = 'business'
    account.cancel_at_period_end = True
    add(db, 'before', END - timedelta(seconds=1))
    add(db, 'after', END)
    db.commit()
    assert usage.allowance_period(db, 7, END - timedelta(seconds=1)).plan == 'business'
    assert usage.allowance_period(db, 7, END).plan == 'free'
    account.current_period_end = grant.expires_at = datetime(2027, 2, 28, 10, 11, 12)
    grant.activated_at = END
    account.plan = grant.plan = 'plus'
    account.status = 'active'
    account.cancel_at_period_end = False
    db.commit()
    period = usage.allowance_period(db, 7, END)
    assert period.plan == 'plus' and period.start == END
    assert usage.used(db, 7, 'ocr', period=period) == 1


def test_existing_subscription_changed_midcycle_retains_earlier_usage(db):
    grant = db.get(DemoSubscription, 7)
    grant.expires_at = None
    grant.activated_at = datetime(2026, 12, 31)
    add(db, 'before-upgrade', START)
    db.commit()
    assert usage.allowance_period(db, 7).start == START
    assert usage.used(db, 7, 'ocr') == 1


def test_free_and_admin_use_calendar_month(db):
    assert usage.allowance_period(db, 8).plan == 'free'
    db.get(DemoSubscription, 7).status = 'admin_assigned'
    add(db, 'old', START)
    add(db, 'new', datetime(2027, 1, 1))
    db.commit()
    period = usage.allowance_period(db, 7)
    assert period.basis == 'calendar' and period.plan == 'plus'
    assert period.start == datetime(2027, 1, 1) and period.end == datetime(2027, 2, 1)
    assert usage.used(db, 7, 'ocr') == 1


def test_leap_year_and_long_prepaid_periods_do_not_drift(db):
    account = db.get(PruvsStripeAccount, 7)
    grant = db.get(DemoSubscription, 7)
    grant.activated_at = datetime(2028, 1, 31, 12)
    account.current_period_end = grant.expires_at = datetime(2029, 1, 31, 12)
    db.commit()
    period = usage.allowance_period(db, 7, datetime(2028, 3, 1))
    assert period.start == datetime(2028, 2, 29, 12) and period.end == datetime(2028, 3, 31, 12)
    grant.activated_at = period.start
    account.current_period_end = grant.expires_at = period.end
    db.commit()
    assert usage.allowance_period(db, 7, datetime(2028, 3, 30)) == period


def test_paid_sync_keeps_window_on_upgrade_then_advances_at_renewal(db, monkeypatch):
    from datetime import timezone
    from unittest.mock import Mock
    from app.react_app import billing

    monkeypatch.setenv('PRUVS_STRIPE_MODE', 'test')
    stripe = Mock()
    account = db.get(PruvsStripeAccount, 7)
    account.customer_id = 'cus_test'
    account.price_id = 'price_plus'
    add(db, 'pre-upgrade', START)
    db.commit()

    def sync(plan, start, end, invoice_id):
        price_id = 'price_' + plan
        stripe.v1.prices.retrieve.return_value = {
            'livemode': False, 'currency': 'ron',
            'product': {'metadata': {'pruvs_app': 'core', 'pruvs_plan': plan}}}
        sub = {'id': 'sub_one', 'customer': 'cus_test', 'status': 'active', 'latest_invoice': invoice_id,
               'items': {'data': [{'price': price_id, 'quantity': 1,
                                   'current_period_start': int(start.replace(tzinfo=timezone.utc).timestamp()),
                                   'current_period_end': int(end.replace(tzinfo=timezone.utc).timestamp())}]}}
        invoice = {'id': invoice_id, 'customer': 'cus_test', 'currency': 'ron', 'subscription': 'sub_one',
                   'amount_paid': 1000, 'status': 'paid',
                   'lines': {'data': [{'price': price_id, 'amount': 1000}]}}
        assert billing._sync_paid(db, sub, stripe, invoice) == 7
        db.commit()

    sync('business', START + timedelta(days=2), END, 'in_upgrade')
    assert usage.allowance_period(db, 7).start == START
    assert usage.used(db, 7, 'ocr') == 1
    sync('plus', END, datetime(2027, 2, 28, 10, 11, 12), 'in_renewal')
    period = usage.allowance_period(db, 7, END)
    assert period.plan == 'plus' and period.start == END
    assert usage.used(db, 7, 'ocr', period=period) == 0
