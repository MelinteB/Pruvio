"""Sandbox-only merchant SaaS subscriptions; never processes merchant POS payments."""
import html
import json
import os
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.react_app.stripe_tax_policy import catalog_tax_policy
from app.react_app.subscription_schedule import lower_tier, schedule_downgrade, pending_downgrade, cancel_downgrade
from app.react_app.staging_stripe_catalog import ready as stage_catalog_ready
from .db import get_db
from .models import Merchant, Staff, Store, Program, utcnow
from .security import merchant_actor
from .billing_models import (
    BusinessBillingPlan as Plan, BusinessBillingAccount as Account,
    BusinessBillingCheckout as Checkout, BusinessBillingInvoice as Invoice,
    BusinessBillingEvent as Event, BusinessBillingEmail as Email, BusinessPlanDetails as Details,
)

from .subscription_entitlements import extension_ready, usage_counts, ai_used

router = APIRouter(tags=['Merchant SaaS billing'])

# Provisional sandbox offers, not an approved live price list.
DEFAULTS = {
    'starter': dict(name='Starter', price_minor=9900, locations=1, staff=3, programs=1, ai_credits=30,
                    description='Loyalty programs, QR vouchers and campaign tools for one location.'),
    'growth': dict(name='Growth', price_minor=24900, locations=3, staff=15, programs=5, ai_credits=120,
                   description='Multi-location loyalty, campaign tools and advanced merchant reporting.'),
    'enterprise': dict(name='Enterprise', price_minor=49900, locations=10, staff=50, programs=20, ai_credits=300,
                       description='Multi-location merchant operations and expanded campaign allowances.'),
}

def read(obj, key, default=None):
    if obj is None:
        return default
    return obj.get(key, default) if hasattr(obj, 'get') else getattr(obj, key, default)

def ident(obj):
    return obj if isinstance(obj, str) else read(obj, 'id')

def records(obj):
    return read(obj, 'data', []) or []

def instant(timestamp):
    return datetime.fromtimestamp(int(timestamp), tz=timezone.utc) if timestamp else None

def aware(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value

def flag(key):
    return os.getenv(key, '').strip().lower() == 'true'

def sandbox():
    return (flag('PRUVS_PLATFORM_COMBINED_STAGING')
            and os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower() == 'test')

def configured():
    return (sandbox() and os.getenv('STRIPE_SECRET_KEY', '').startswith(('sk_test_', 'rk_test_'))
            and os.getenv('STRIPE_BUSINESS_WEBHOOK_SECRET', '').startswith('whsec_'))

def client(require_enabled=True):
    if not sandbox():
        raise HTTPException(503, 'Merchant payments are sandbox-only in this release.')
    key = os.getenv('STRIPE_SECRET_KEY', '')
    if not key.startswith(('sk_test_', 'rk_test_')):
        raise HTTPException(503, 'Stripe sandbox credentials are missing or invalid.')
    if require_enabled and (not flag('PRUVS_BUSINESS_STRIPE_ENABLED') or not configured()):
        raise HTTPException(503, 'Merchant sandbox checkout is disabled.')
    import stripe
    return stripe.StripeClient(key, stripe_version='2026-11-18.endive')

def origin():
    raw = os.getenv('PRUVS_PUBLIC_URL', '').rstrip('/')
    parsed = urlparse(raw)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise HTTPException(503, 'A secure staging origin is required.')
    return raw

def secure_stripe_url(url):
    parsed = urlparse(str(url or ''))
    return (str(url) if parsed.scheme == 'https' and parsed.hostname
            and (parsed.hostname == 'stripe.com' or parsed.hostname.endswith('.stripe.com'))
            and not parsed.username and not parsed.password else None)

def owner(staff=Depends(merchant_actor)):
    if staff.role != 'owner':
        raise HTTPException(403, 'Only the merchant owner can manage subscription billing.')
    return staff

def operator(staff=Depends(merchant_actor)):
    if staff.role != 'platform_admin':
        raise HTTPException(403, 'Platform administrator access required.')
    return staff

def billing_schema_ready(db):
    inspector = inspect(db.connection())
    for model in (Plan, Account, Checkout, Invoice, Event, Email):
        name = model.__tablename__
        if not inspector.has_table(name):
            return False
        actual = {column['name'] for column in inspector.get_columns(name)}
        if not set(model.__table__.columns.keys()).issubset(actual):
            return False
    return True


def require_billing_schema(db: Session = Depends(get_db)):
    if not billing_schema_ready(db):
        raise HTTPException(503, 'Business billing database migration is pending.')


RO_DEFAULTS = {
    'starter':('Starter','Programe de fidelitate, vouchere QR și instrumente pentru campanii într-o singură locație.'),
    'growth':('Growth','Fidelizare în mai multe locații, instrumente pentru campanii și rapoarte avansate.'),
    'enterprise':('Enterprise','Operațiuni în mai multe locații și limite extinse pentru campanii.'),
}

def details_dict(db,key):
    d=db.get(Details,key) if extension_ready(db) else None
    name,desc=RO_DEFAULTS[key]
    return dict(name_ro=d.name_ro if d else name,description_ro=d.description_ro if d else desc,
                interval=d.interval if d else 'month',interval_count=d.interval_count if d else 1,
                features_en=json.loads(d.features_en) if d else [],features_ro=json.loads(d.features_ro) if d else [])

def plan_dict(db, key):
    if key not in DEFAULTS:
        raise HTTPException(404, 'Unknown Business plan.')
    row = db.get(Plan, key) if billing_schema_ready(db) else None
    if row is None:
        return dict(DEFAULTS[key], key=key, currency='ron', stripe_ready=False,
                    stripe_price_id=None, version=0, **details_dict(db,key))
    return dict(key=key, name=row.name, price_minor=row.price_minor, currency=row.currency,
                locations=row.locations, staff=row.staff, programs=row.programs,
                ai_credits=row.ai_credits, description=row.description, version=row.version,
                stripe_price_id=row.stripe_price_id, stripe_ready=bool(row.stripe_price_id), **details_dict(db,key))

def catalog(db):
    return [plan_dict(db, key) for key in DEFAULTS]

def invoice_json(row):
    return dict(invoice_id=row.invoice_id, merchant_id=row.merchant_id, plan=row.plan,
                amount_paid=row.amount_paid, currency=row.currency, paid_at=row.paid_at,
                stripe_fee_minor=row.stripe_fee_minor, stripe_net_minor=row.stripe_net_minor,
                settlement_currency=row.settlement_currency, reconciliation_status=row.reconciliation_status,
                fiscal_status=row.fiscal_status, hosted_invoice_url=secure_stripe_url(row.hosted_invoice_url))

def usage(db, mid):
    return {**usage_counts(db,mid),'ai_credits_consumed':ai_used(db,mid)}

@router.get('/v1/merchant/billing')
def merchant_billing(staff=Depends(owner), db:Session=Depends(get_db)):
    ready = billing_schema_ready(db)
    if not ready:
        return {'mode':'sandbox','payment_available':False,'schema_ready':False,
                'plans':catalog(db),'plan':None,'status':'migration_pending','paid_through':None,
                'has_customer':False,'cancel_at_period_end':False,
                'usage':usage(db,staff.merchant_id),'invoices':[],
                'allowance_enforcement':False,'fiscal_provider_configured':False}
    row = db.get(Account, staff.merchant_id)
    invoices = db.scalars(select(Invoice).where(Invoice.merchant_id == staff.merchant_id)
                         .order_by(Invoice.paid_at.desc()).limit(50)).all()
    pending_change=None
    scheduled_downgrade=None
    current_price=None
    if row and row.subscription_id and configured():
        try:
            api=client(require_enabled=False)
            if row.price_id:
                price=api.v1.prices.retrieve(row.price_id)
                recurring=read(price,'recurring')
                current_price={'price_minor':read(price,'unit_amount'),'currency':read(price,'currency'),
                    'interval':read(recurring,'interval'),'interval_count':read(recurring,'interval_count')}
            subscription=api.v1.subscriptions.retrieve(row.subscription_id)
            pending_change=bool(read(subscription,'schedule') or read(subscription,'pending_update'))
            scheduled_downgrade=pending_downgrade(api,subscription,'business')
        except Exception:
            pass
    return {'mode':'sandbox', 'schema_ready':True, 'current_price':current_price,'pending_change':pending_change,'scheduled_downgrade':scheduled_downgrade, 'payment_available': flag('PRUVS_BUSINESS_STRIPE_ENABLED') and configured() and stage_catalog_ready('business'),
            'plans':catalog(db), 'plan':row.plan if row else None, 'status':row.status if row else 'none',
            'paid_through':row.paid_through if row else None,
            'current_price_id':row.price_id if row else None,
            'has_customer':bool(row and row.customer_id),
            'cancel_at_period_end':bool(row and row.cancel_at_period_end),
            'usage':usage(db, staff.merchant_id), 'invoices':[invoice_json(x) for x in invoices],
            'allowance_enforcement':bool(row and row.subscription_id), 'extension_ready':extension_ready(db), 'fiscal_provider_configured':False}

@router.get('/v1/platform/billing/plans')
def admin_plans(staff=Depends(operator), db:Session=Depends(get_db)):
    return catalog(db)

def bounded_int(value, label, maximum=100000):
    if isinstance(value, bool):
        raise HTTPException(422, label + ' must be an integer.')
    try:
        result = int(str(value))
    except (ValueError, TypeError):
        raise HTTPException(422, label + ' must be an integer.')
    if str(value) != str(result) or not 1 <= result <= maximum:
        raise HTTPException(422, label + ' is outside the permitted range.')
    return result

@router.put('/v1/platform/billing/plans/{key}', dependencies=[Depends(require_billing_schema)])
def save_plan(key:str, body:dict, staff=Depends(operator), db:Session=Depends(get_db)):
    if not sandbox():
        raise HTTPException(503, 'Sandbox catalog only.')
    row = db.scalar(select(Plan).where(Plan.key == key).with_for_update())
    before = plan_dict(db, key)
    if body.get('version') != before['version']:
        raise HTTPException(409, 'Plan changed. Reload before saving.')
    try:
        value = Decimal(str(body.get('price', before['price_minor']/100)))
        if not value.is_finite() or value < 1 or value > 100000 or value.as_tuple().exponent < -2:
            raise ValueError()
        minor = int(value*100)
    except (InvalidOperation, ValueError):
        raise HTTPException(422, 'Invalid RON amount.')
    desc = str(body.get('description', before['description'])).strip()
    if not 1 <= len(desc) <= 400:
        raise HTTPException(422, 'Description must contain 1–400 characters.')
    limits = {k:bounded_int(body.get(k, before[k]), k) for k in ('locations','staff','programs','ai_credits')}
    if not extension_ready(db):
        raise HTTPException(503,'Extended subscription catalog migration is pending.')
    def txt(field,maximum):
        v=str(body.get(field,before[field])).strip()
        if not 1<=len(v)<=maximum:
            raise HTTPException(422,'Invalid subscription text.')
        return v
    name=txt('name',60)
    name_ro=txt('name_ro',60)
    desc_ro=txt('description_ro',400)
    interval=str(body.get('interval',before['interval']))
    if interval not in ('month','year'):
        raise HTTPException(422,'Choose monthly or annual billing.')
    interval_count=bounded_int(body.get('interval_count',before['interval_count']),'Billing period',12 if interval=='month' else 3)
    features={}
    for field in ('features_en','features_ro'):
        lines=body.get(field,before[field])
        if not isinstance(lines,list) or len(lines)>20 or any(not isinstance(x,str) or not x.strip() or len(x)>150 for x in lines):
            raise HTTPException(422,'Provide up to 20 feature descriptions per language.')
        features[field]=json.dumps([x.strip() for x in lines])

    if row is None:
        row = Plan(key=key, name=before['name'], currency='ron')
        db.add(row)
    if minor != before['price_minor'] or interval!=before['interval'] or interval_count!=before['interval_count']:
        row.stripe_price_id = None
    row.name=name
    row.price_minor = minor
    row.description = desc
    for k,v in limits.items():
        setattr(row,k,v)
    row.version = before['version'] + 1
    db.flush()
    details=db.get(Details,key)
    if details is None:
        details=Details(key=key);db.add(details)
    details.name_ro,details.description_ro=name_ro,desc_ro
    details.interval,details.interval_count=interval,interval_count
    details.features_en,details.features_ro=features['features_en'],features['features_ro']
    db.commit()
    return plan_dict(db,key)

@router.post('/v1/platform/billing/plans/{key}/publish', dependencies=[Depends(require_billing_schema)])
def publish_plan(key:str, body:dict, staff=Depends(operator), db:Session=Depends(get_db)):
    stripe=client(require_enabled=False)
    policy=catalog_tax_policy(stripe)
    row=db.scalar(select(Plan).where(Plan.key==key).with_for_update())
    if not row or body.get('version')!=row.version or key not in DEFAULTS:
        raise HTTPException(409,'Save the plan and use its current version before publishing.')
    offer=plan_dict(db,key)
    product_id='pruvs_business_'+key
    metadata={'pruvs_app':'business','pruvs_plan':key}
    params={'name':'Pruvs Business '+row.name,'description':row.description,'metadata':metadata}
    if policy['tax_code']:
        params['tax_code']=policy['tax_code']
    try:
        # Fixed product identity allows retries without creating duplicate products.
        import stripe as stripe_module
        try:
            product=stripe.v1.products.retrieve(product_id)
        except stripe_module.InvalidRequestError as exc:
            if getattr(exc,'code',None)!='resource_missing':
                raise
            product=stripe.v1.products.create({'id':product_id,**params},
                    {'idempotency_key':'pruvs-business-product-'+key})
        if read(read(product,'metadata',{}),'pruvs_app')!='business' or read(read(product,'metadata',{}),'pruvs_plan')!=key:
            raise ValueError('Product identity conflict')
        stripe.v1.products.update(product_id,params)
        if not row.stripe_price_id:
            price=stripe.v1.prices.create({'product':product_id,'currency':'ron','unit_amount':row.price_minor,
                     'tax_behavior':policy['tax_behavior'],'recurring':{'interval':offer['interval'],'interval_count':offer['interval_count']},
                     'metadata':{**metadata,'catalog_version':str(row.version)}},
                     {'idempotency_key':f'pruvs-business-{key}-v{row.version}'})
            row.stripe_price_id=ident(price)
        if not row.stripe_price_id:
            raise ValueError('No Stripe Price ID')
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(502,'Could not publish Business sandbox price.')
    return plan_dict(db,key)


@router.post('/v1/platform/billing/plans/{key}/attach-price', dependencies=[Depends(require_billing_schema)])
def attach_price(key:str, body:dict, staff=Depends(operator), db:Session=Depends(get_db)):
    row = db.scalar(select(Plan).where(Plan.key == key).with_for_update())
    price_id = str(body.get('price_id','')).strip()
    if row is None or body.get('version') != row.version or not price_id.startswith('price_'):
        raise HTTPException(409, 'Save the plan and supply its current version and Stripe Price ID.')
    stripe = client(require_enabled=False)
    policy = catalog_tax_policy(stripe)
    try:
        price = stripe.v1.prices.retrieve(price_id, {'expand':['product']})
    except Exception:
        raise HTTPException(422, 'Price could not be verified in the sandbox.')
    offer=plan_dict(db,key)
    recurring, product = read(price,'recurring'), read(price,'product')
    meta = read(product,'metadata',{})
    if (read(price,'livemode') is not False or read(price,'active') is not True
            or read(price,'currency') != 'ron' or read(price,'unit_amount') != row.price_minor
            or read(price,'tax_behavior') != policy['tax_behavior']
            or (policy['tax_code'] and read(product,'tax_code') != policy['tax_code'])
            or read(recurring,'interval') != offer['interval'] or read(recurring,'interval_count') != offer['interval_count']
            or read(product,'active') is not True or read(meta,'pruvs_app') != 'business'
            or read(meta,'pruvs_plan') != key):
        raise HTTPException(422, 'Price must match the Business product, RON amount and billing interval.')
    row.stripe_price_id = price_id
    row.version += 1
    db.commit()
    return plan_dict(db,key)

@router.post('/v1/merchant/billing/checkout', dependencies=[Depends(require_billing_schema)])
def checkout(body:dict, staff=Depends(owner), db:Session=Depends(get_db)):
    if not stage_catalog_ready('business'):
        raise HTTPException(503,'Staging Business Stripe catalog verification is pending.')
    stripe = client()
    policy = catalog_tax_policy(stripe)
    mid = staff.merchant_id
    merchant = db.scalar(select(Merchant).where(Merchant.id == mid).with_for_update())
    plan = plan_dict(db, str(body.get('plan','')).lower())
    if not plan['stripe_ready']:
        raise HTTPException(409, 'This plan has no approved sandbox price.')
    account = db.get(Account, mid)
    if account and account.subscription_id and account.status not in ('canceled','incomplete_expired','none'):
        raise HTTPException(409, 'Manage your existing subscription before starting another.')
    recent = db.scalar(select(Checkout).where(Checkout.merchant_id == mid,
                      Checkout.state.in_(('open','complete'))).order_by(Checkout.created_at.desc()).limit(1))
    try:
        if recent and recent.state == 'open':
            old = stripe.v1.checkout.sessions.retrieve(recent.session_id)
            if read(old,'status') == 'open':
                if recent.plan != plan['key']:
                    raise HTTPException(409, 'Complete or expire your previous checkout first.')
                url = secure_stripe_url(read(old,'url'))
                if url:
                    return {'checkout_url':url}
                raise HTTPException(502, 'Checkout URL is unavailable.')
            recent.state = 'expired' if read(old,'status') == 'expired' else 'complete'
            db.flush()
            if recent.state == 'complete':
                db.commit()
                raise HTTPException(409, 'Your previous checkout is awaiting payment confirmation.')
        elif recent and recent.state == 'complete':
            raise HTTPException(409, 'Your previous checkout is awaiting payment confirmation.')
        if account is None:
            account = Account(merchant_id=mid)
            db.add(account)
        if not account.customer_id:
            customer = stripe.v1.customers.create(
                {'name':merchant.name,'email':staff.email,
                 'metadata':{'pruvs_app':'business','merchant_id':mid}},
                {'idempotency_key':'pruvs-business-customer-'+mid})
            account.customer_id = ident(customer)
            if not account.customer_id:
                raise HTTPException(502, 'Could not identify Stripe customer.')
        meta = {'pruvs_app':'business','merchant_id':mid,'pruvs_plan':plan['key']}
        # Per-merchant lock prevents competing requests; Stripe idempotency covers an ambiguous API response.
        attempt = int(utcnow().timestamp()) // 60
        result = stripe.v1.checkout.sessions.create({
            'mode':'subscription','locale':'ro' if body.get('language')=='ro' else 'en','automatic_tax':{'enabled':policy['automatic_tax']},'integration_identifier':'pruvs_business_mynkqphw',
            'customer':account.customer_id, 'client_reference_id':mid,
            'line_items':[{'price':plan['stripe_price_id'],'quantity':1}],
            'billing_address_collection':'required','tax_id_collection':{'enabled':True},
            'customer_update':{'name':'auto','address':'auto'},
            'metadata':meta, 'subscription_data':{'metadata':meta},
            'expires_at':attempt*60+35*60,
            'success_url':origin()+'/business/?billing=success',
            'cancel_url':origin()+'/business/?billing=cancelled'},
            {'idempotency_key':f'pruvs-business-{mid}-{plan["stripe_price_id"]}-{attempt}'})
        url = secure_stripe_url(read(result,'url'))
        if not url or not ident(result):
            raise HTTPException(502, 'Stripe returned an invalid checkout.')
        db.add(Checkout(session_id=ident(result),merchant_id=mid,staff_id=staff.id,
                        customer_id=account.customer_id,price_id=plan['stripe_price_id'],plan=plan['key']))
        db.commit()
        return {'checkout_url':url}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(502, 'Could not create merchant sandbox checkout.')

@router.post('/v1/merchant/billing/change-plan', dependencies=[Depends(require_billing_schema)])
def change_plan(body:dict,staff=Depends(owner),db:Session=Depends(get_db)):
    stripe=client()
    if not stage_catalog_ready('business') or not extension_ready(db):
        raise HTTPException(503,'Subscription change setup is pending.')
    account=db.get(Account,staff.merchant_id)
    offer=plan_dict(db,str(body.get('plan','')).lower())
    if not account or not account.subscription_id or account.status!='active' or not offer['stripe_ready']:
        raise HTTPException(409,'An active subscription and published target plan are required.')
    if account.plan==offer['key'] and account.price_id==offer['stripe_price_id']:
        raise HTTPException(409,'This is already your current plan.')
    counts=usage(db,staff.merchant_id)
    if any(counts[k]>offer[k] for k in ('locations','staff','programs')):
        raise HTTPException(409,'Reduce current resource usage before switching to this plan.')
    if not lower_tier('business',account.plan,offer['key']) and counts['ai_credits_consumed'] is not None and counts['ai_credits_consumed']>offer['ai_credits']:
        raise HTTPException(409,'Current monthly AI usage exceeds the selected plan allowance.')
    try:
        sub=stripe.v1.subscriptions.retrieve(account.subscription_id)
        items=records(read(sub,'items'))
        if (ident(read(sub,'customer'))!=account.customer_id or read(sub,'status')!='active'
            or read(sub,'cancel_at_period_end') or read(sub,'pending_update') or read(sub,'schedule')
            or len(items)!=1 or read(items[0],'quantity',1)!=1
            or ident(read(items[0],'price'))!=account.price_id):
            raise HTTPException(409,'Resolve the existing subscription change or cancellation first.')
        price=stripe.v1.prices.retrieve(offer['stripe_price_id'],{'expand':['product']})
        product=read(price,'product')
        meta=read(product,'metadata',{})
        recurring=read(price,'recurring')
        if (read(price,'livemode') is not False or read(price,'active') is not True
            or read(price,'currency')!='ron' or read(price,'unit_amount')!=offer['price_minor']
            or read(recurring,'interval')!=offer['interval'] or read(recurring,'interval_count')!=offer['interval_count']
            or read(meta,'pruvs_app')!='business' or read(meta,'pruvs_plan')!=offer['key']):
            raise HTTPException(409,'Target Stripe price does not match the catalog.')
        open_invoices=stripe.v1.invoices.list({'subscription':account.subscription_id,'status':'open','limit':1})
        if read(open_invoices,'data',[]):
            raise HTTPException(409,'Resolve the open invoice before changing plans.')
        if lower_tier('business',account.plan,offer['key']):
            return schedule_downgrade(stripe,sub,offer,'business',account.paid_through,body.get('confirm_downgrade'))
        # Target-specific portal config, separate from the normal billing portal.
        config=stripe.v1.billing_portal.configurations.create({
            'name':'Pruvs Business change '+offer['key'],
            'default_return_url':origin()+'/business/?billing=changed',
            'features':{'payment_method_update':{'enabled':True},'subscription_update':{'enabled':True,'default_allowed_updates':['price'],
                'proration_behavior':'always_invoice',
                'products':[{'product':ident(product),'prices':[offer['stripe_price_id']]}]}}},
            {'idempotency_key':'pruvs-change-v2-'+hashlib.sha256(offer['stripe_price_id'].encode()).hexdigest()})
        session=stripe.v1.billing_portal.sessions.create({'customer':account.customer_id,
            'configuration':ident(config),'return_url':origin()+'/business/',
            'locale':'ro' if body.get('language')=='ro' else 'en',
            'flow_data':{'type':'subscription_update_confirm',
                'subscription_update_confirm':{'subscription':account.subscription_id,
                    'items':[{'id':ident(items[0]),'price':offer['stripe_price_id'],'quantity':1}]},
                'after_completion':{'type':'redirect','redirect':{'return_url':origin()+'/business/?billing=changed'}}}})
        url=secure_stripe_url(read(session,'url'))
        if not url:raise ValueError('Missing portal URL')
        return {'url':url}
    except HTTPException:
        raise
    except Exception as exc:
        import logging
        logging.getLogger('pruvs.billing').warning('Stripe plan-change confirmation failed: %s code=%s param=%s',type(exc).__name__,getattr(exc,'code',None),getattr(exc,'param',None))
        raise HTTPException(502,'Stripe could not open the plan change confirmation.')


@router.post('/v1/merchant/billing/cancel-downgrade',dependencies=[Depends(require_billing_schema)])
def cancel_scheduled_downgrade(staff=Depends(owner),db:Session=Depends(get_db)):
    stripe=client()
    account=db.get(Account,staff.merchant_id)
    if not account or not account.subscription_id:raise HTTPException(409,'No active subscription.')
    try:
        sub=stripe.v1.subscriptions.retrieve(account.subscription_id)
        if ident(read(sub,'customer'))!=account.customer_id or ident(sub)!=account.subscription_id or read(sub,'livemode') is not False:
            raise HTTPException(409,'Subscription ownership could not be verified.')
        return cancel_downgrade(stripe,sub,'business')
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Unable to cancel the scheduled downgrade. Refresh billing.')


@router.post('/v1/merchant/billing/portal', dependencies=[Depends(require_billing_schema)])
def portal(body:dict,staff=Depends(owner),db:Session=Depends(get_db)):
    stripe = client()
    row = db.get(Account,staff.merchant_id)
    config = os.getenv('STRIPE_BUSINESS_PORTAL_CONFIG_ID','').strip()
    if not row or not row.customer_id or not config:
        raise HTTPException(409,'Business billing portal is not configured.')
    try:
        session = stripe.v1.billing_portal.sessions.create({'customer':row.customer_id,
                  'configuration':config,'locale':'ro' if body.get('language')=='ro' else 'en','return_url':origin()+'/business/'})
        url = secure_stripe_url(read(session,'url'))
    except Exception:
        raise HTTPException(502,'Unable to open billing portal.')
    if not url:
        raise HTTPException(502,'Invalid billing portal destination.')
    return {'url':url}

def subscription_id(invoice):
    return ident(read(invoice,'subscription')) or ident(read(read(read(invoice,'parent'),'subscription_details'),'subscription'))

def paid_through(sub):
    items = records(read(sub,'items'))
    return instant(read(sub,'current_period_end') or (read(items[0],'current_period_end') if items else None))

def record_paid(db, stripe, data):
    cid, sid, iid = ident(read(data,'customer')), subscription_id(data), ident(data)
    if not cid or not sid or not iid or read(data,'status') != 'paid' or int(read(data,'amount_paid',0)) < 0:
        return []
    if read(data,'paid_out_of_band') is True:
        return []
    account = db.scalar(select(Account).where(Account.customer_id == cid).with_for_update())
    if account is None:
        return []  # Core or unrelated Stripe customer.
    recorded=db.get(Invoice,iid)
    sub = stripe.v1.subscriptions.retrieve(sid)
    if ident(read(sub,'customer')) != cid or read(sub,'status') not in ('active','trialing'):
        raise ValueError('Subscription not payable for this customer')
    items = records(read(sub,'items'))
    if len(items) != 1 or read(items[0],'quantity',1) != 1:
        raise ValueError('Unexpected subscription items')
    actual_price = ident(read(items[0],'price'))
    local = db.scalar(select(Checkout).where(Checkout.subscription_id == sid))
    if local is None:
        # Handles invoice arriving before checkout.session.completed.
        sessions = stripe.v1.checkout.sessions.list({'subscription':sid,'limit':10})
        for item in records(sessions):
            candidate = db.get(Checkout,ident(item))
            if candidate and candidate.customer_id == cid and candidate.merchant_id == account.merchant_id:
                local = candidate
                break
    if local is None or local.merchant_id != account.merchant_id or local.customer_id != cid:
        raise ValueError('No matching merchant checkout')
    plan_key=local.plan
    price_changed=account.subscription_id==sid and actual_price!=account.price_id
    latest_invoice=ident(read(sub,'latest_invoice'))
    if recorded and not price_changed:
        return []
    if latest_invoice and latest_invoice!=iid:
        # Never grant a new or extended paid period from a stale invoice event.
        if recorded:
            return []
        raise ValueError('Historical invoice requires reconciliation')
    if account.subscription_id==sid:
        plan_key=account.plan
        if actual_price!=account.price_id:
            # Paid invoice must belong to this subscription and contain the target price.
            if ident(read(sub,'latest_invoice'))!=iid:
                raise ValueError('Plan change invoice is not the latest subscription invoice')
            lines=records(read(data,'lines'))
            if read(read(data,'lines'),'has_more') or not any(
                (ident(read(line,'price')) or ident(read(read(read(line,'pricing'),'price_details'),'price')))==actual_price
                and int(read(line,'amount',0))>=0 for line in lines):
                raise ValueError('No verified paid invoice line for target price')
            verified=stripe.v1.prices.retrieve(actual_price,{'expand':['product']})
            meta=read(read(verified,'product'),'metadata',{})
            plan_key=read(meta,'pruvs_plan')
            if (read(verified,'livemode') is not False or read(verified,'currency')!='ron'
                or read(meta,'pruvs_app')!='business' or plan_key not in DEFAULTS):
                raise ValueError('Unrecognized Business plan change')
    elif actual_price!=local.price_id or int(read(data,'amount_paid',0))<=0:
        raise ValueError('Initial subscription requires matching paid checkout')
    if account.subscription_id and account.subscription_id != sid and account.status not in ('canceled','incomplete_expired','none'):
        raise ValueError('Existing merchant subscription conflict')
    if str(read(data,'currency','')).lower() != 'ron':
        raise ValueError('Unexpected invoice currency')
    end = paid_through(sub)
    if not end:
        raise ValueError('Missing subscription billing period')
    account.subscription_id,account.price_id,account.plan = sid,actual_price,plan_key
    account.status = read(sub,'status')
    account.paid_through = end if price_changed or not account.paid_through else max(aware(account.paid_through),end)
    account.cancel_at_period_end = bool(read(sub,'cancel_at_period_end'))
    account.updated_at = utcnow()
    local.subscription_id,local.state = sid,'paid'
    date = instant(read(read(data,'status_transitions'),'paid_at')) or utcnow()
    invoice = Invoice(invoice_id=iid,merchant_id=account.merchant_id,subscription_id=sid,
        plan=plan_key,amount_paid=int(read(data,'amount_paid')),currency='ron',paid_at=date,
        hosted_invoice_url=secure_stripe_url(read(data,'hosted_invoice_url')))
    if recorded:
        return []  # refresh account state without duplicating invoice or notifications
    db.add(invoice)
    db.flush()
    recipient = db.get(Staff,local.staff_id)
    target = os.getenv('STRIPE_OWNER_EMAIL','').strip()
    addresses = []
    if recipient and recipient.merchant_id == account.merchant_id and recipient.active and recipient.role == 'owner':
        addresses.append(('merchant',recipient.email))
    if target and all(target.casefold()!=email.casefold() for _,email in addresses):
        addresses.append(('platform',target))
    ids=[]
    for role,email in addresses:
        key=iid+'-'+role
        db.add(Email(id=key,invoice_id=iid,recipient=email,recipient_role=role))
        ids.append(key)
    return ids

def process_event(db,stripe,event):
    kind = read(event,'type','')
    data = read(read(event,'data'),'object')
    if kind in ('invoice.paid','invoice.payment_succeeded'):
        return record_paid(db,stripe,data)
    if kind in ('checkout.session.completed','checkout.session.async_payment_failed','checkout.session.expired'):
        local = db.get(Checkout,ident(data))
        if local and local.customer_id == ident(read(data,'customer')) and local.merchant_id == read(data,'client_reference_id'):
            if kind == 'checkout.session.completed' and local.state != 'paid':
                local.subscription_id,local.state = ident(read(data,'subscription')),'complete'
            elif local.state != 'paid':
                local.state = 'expired' if kind.endswith('expired') else 'failed'
    elif kind in ('customer.subscription.updated','customer.subscription.deleted','invoice.payment_failed'):
        sid = subscription_id(data) if kind == 'invoice.payment_failed' else ident(data)
        account = db.scalar(select(Account).where(Account.subscription_id == sid).with_for_update()) if sid else None
        if account and account.customer_id == ident(read(data,'customer')):
            # Re-read current Stripe state for out-of-order subscription events.
            if kind == 'customer.subscription.deleted':
                account.status = 'canceled'
            else:
                current = stripe.v1.subscriptions.retrieve(sid)
                account.status = read(current,'status','unknown')
                account.cancel_at_period_end = bool(read(current,'cancel_at_period_end'))
                items=records(read(current,'items'))
                if read(current,'status')=='active' and len(items)==1 and ident(read(items[0],'price'))!=account.price_id:
                    latest=ident(read(current,'latest_invoice'))
                    if latest:
                        invoice=stripe.v1.invoices.retrieve(latest)
                        if read(invoice,'status')=='paid':
                            return record_paid(db,stripe,invoice)
            account.updated_at=utcnow()
    return []

def deliver_email(db, key):
    if not flag('PRUVS_SANDBOX_EMAIL_ENABLED'):
        return False
    token,sender = os.getenv('RESEND_API_KEY'),os.getenv('PRUVS_INVOICE_FROM_EMAIL')
    if not token or not sender:
        return False
    notice=db.scalar(select(Email).where(Email.id == key).with_for_update())
    if not notice or notice.status == 'sent' or notice.attempts >= 5:
        return bool(notice and notice.status == 'sent')
    row=db.get(Invoice,notice.invoice_id)
    link=secure_stripe_url(row.hosted_invoice_url) if row else None
    if not link:
        notice.status='error';db.commit();return False
    notice.attempts+=1
    try:
        result=requests.post('https://api.resend.com/emails',timeout=12,
            headers={'Authorization':'Bearer '+token,'Idempotency-Key':'pruvs-business-'+key},
            json={'from':sender,'to':[notice.recipient],
                  'subject':'[SANDBOX] Pruvs Business payment confirmation',
                  'html':'<p>Sandbox subscription payment recorded: '+html.escape(row.plan)+' · '
                  +str(row.amount_paid/100)+' '+row.currency.upper()+'</p><p><a href="'+html.escape(link,quote=True)
                  +'">Stripe payment invoice</a></p><p>Test document only; not a Romanian fiscal invoice.</p>'})
        result.raise_for_status()
        notice.status='sent';notice.sent_at=utcnow()
    except Exception:
        notice.status='error'
    db.commit()
    return notice.status=='sent'

@router.post('/v1/stripe/webhook', dependencies=[Depends(require_billing_schema)])
async def webhook(request:Request,db:Session=Depends(get_db)):
    stripe_client=client()
    import stripe
    body=await request.body()
    if len(body)>1024*1024:
        raise HTTPException(413,'Webhook payload too large.')
    try:
        event=stripe.Webhook.construct_event(body,request.headers.get('stripe-signature',''),
                                             os.environ['STRIPE_BUSINESS_WEBHOOK_SECRET'])
    except (ValueError,stripe.SignatureVerificationError):
        raise HTTPException(400,'Invalid Stripe signature.')
    if read(event,'livemode') is not False or not ident(event):
        raise HTTPException(400,'Not a sandbox event.')
    event_id=ident(event)
    if db.get(Event,event_id):
        return {'received':True,'duplicate':True}
    try:
        emails=process_event(db,stripe_client,event)
        db.add(Event(event_id=event_id,event_type=read(event,'type','unknown')))
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(Event,event_id):
            return {'received':True,'duplicate':True}
        raise HTTPException(503,'Retry event.')
    except Exception:
        db.rollback()
        raise HTTPException(503,'Retry event.')
    for key in emails:
        try:
            deliver_email(db,key)
        except Exception:
            db.rollback()
    return {'received':True}

@router.get('/v1/platform/billing/finance')
def finance(staff=Depends(operator),db:Session=Depends(get_db)):
    # Local invoice totals are not bank settlement or fiscal revenue.
    if not billing_schema_ready(db):
        return {'plans':catalog(db),'schema_ready':False,'subscriptions':[], 'paid_invoices_by_currency':[], 'email_counts':{},'invoices':[], 'fiscal_provider_configured':False,'bank_reconciliation_configured':False}
    invoices=db.scalars(select(Invoice).order_by(Invoice.paid_at.desc()).limit(100)).all()
    stats=db.execute(select(Account.plan,Account.status,func.count()).group_by(Account.plan,Account.status)).all()
    totals=db.execute(select(Invoice.currency,func.sum(Invoice.amount_paid),func.count()).group_by(Invoice.currency)).all()
    notices=db.execute(select(Email.status,func.count()).group_by(Email.status)).all()
    return {'plans':catalog(db),'schema_ready':True,'extension_ready':extension_ready(db),'subscriptions':[{'plan':p,'status':s,'count':n} for p,s,n in stats],
            'paid_invoices_by_currency':[{'currency':c,'amount_minor':a,'count':n} for c,a,n in totals],
            'email_counts':{s:n for s,n in notices},'invoices':[invoice_json(x) for x in invoices],
            'fiscal_provider_configured':False,'bank_reconciliation_configured':False}

@router.post('/v1/platform/billing/invoices/{invoice_id}/reconcile', dependencies=[Depends(require_billing_schema)])
def reconcile(invoice_id:str,staff=Depends(operator),db:Session=Depends(get_db)):
    """Match Stripe invoice payments to actual charge balance transactions, not bank deposits."""
    row=db.scalar(select(Invoice).where(Invoice.invoice_id == invoice_id).with_for_update())
    if not row:
        raise HTTPException(404,'Invoice not found.')
    stripe=client(require_enabled=False)
    try:
        payments=stripe.v1.invoice_payments.list({'invoice':invoice_id,'status':'paid','limit':100})
        if read(payments,'has_more'):
            raise ValueError('Pagination required')
        ids=set();currencies=set();fee=net=allocated=0
        for item in records(payments):
            payment=read(item,'payment')
            pi=ident(read(payment,'payment_intent'))
            amount=int(read(item,'amount_paid',0))
            if read(payment,'type')!='payment_intent' or not pi or amount<=0:
                raise ValueError('Non-Stripe charge payment')
            intent=stripe.v1.payment_intents.retrieve(pi)
            charge_id=ident(read(intent,'latest_charge'))
            charge=stripe.v1.charges.retrieve(charge_id)
            if read(charge,'refunded') or int(read(charge,'amount_refunded',0))>0 or read(charge,'disputed'):
                row.reconciliation_status='risk_review';db.commit();return invoice_json(row)
            if read(charge,'currency')!=row.currency or read(charge,'amount_captured')!=amount or read(charge,'paid') is not True:
                raise ValueError('Partial allocation or currency mismatch')
            tid=ident(read(charge,'balance_transaction'))
            if not tid or tid in ids:
                raise ValueError('Missing or duplicate balance transaction')
            txn=stripe.v1.balance_transactions.retrieve(tid)
            ids.add(tid);currencies.add(read(txn,'currency'))
            fee+=int(read(txn,'fee'));net+=int(read(txn,'net'));allocated+=amount
        if not ids or len(currencies)!=1 or allocated!=row.amount_paid:
            raise ValueError('Payment totals incomplete')
        row.stripe_balance_ids_json=json.dumps(sorted(ids));row.settlement_currency=currencies.pop()
        row.stripe_fee_minor,row.stripe_net_minor=fee,net
        row.reconciliation_status='stripe_matched'
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409,'Stripe fees are not yet fully matchable. Retry or review the payment.')
    return invoice_json(row)

@router.get('/v1/platform/billing/invoices/{invoice_id}/fiscal-preview')
def admin_fiscal_preview(invoice_id:str, staff=Depends(operator),db:Session=Depends(get_db)):
    from app.react_app.fiscal_preview import fiscal_preview
    if not billing_schema_ready(db) or not db.get(Invoice,invoice_id):
        raise HTTPException(404,'No recorded Business invoice.')
    stripe=client(require_enabled=False)
    try:
        invoice=stripe.v1.invoices.retrieve(invoice_id)
    except Exception:
        raise HTTPException(502,'Stripe invoice could not be retrieved.')
    return fiscal_preview(invoice,'business')


@router.get('/v1/platform/billing/email-outbox')
def outbox(staff=Depends(operator),db:Session=Depends(get_db)):
    if not billing_schema_ready(db):
        return []
    rows=db.scalars(select(Email).order_by(Email.id.desc()).limit(100)).all()
    return [{'id':r.id,'invoice_id':r.invoice_id,'recipient_role':r.recipient_role,
             'status':r.status,'attempts':r.attempts} for r in rows]

@router.post('/v1/platform/billing/email-outbox/{key}/retry', dependencies=[Depends(require_billing_schema)])
def retry(key:str,staff=Depends(operator),db:Session=Depends(get_db)):
    if not db.get(Email,key):
        raise HTTPException(404,'Email not found.')
    return {'ok':deliver_email(db,key)}
