"""Stripe Billing for Pruvs (NOT Stripe Connect and NOT a merchant wallet).

No card numbers or Stripe API keys are stored by Pruvs. Only verified Stripe invoices can activate paid access. Disabled by default until sandbox is configured.
"""
import html
import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlparse
import requests
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import String, cast, func, or_
from sqlalchemy.exc import IntegrityError
from app.db.database import get_db, SessionLocal
from app.models.user import User
from app.models.pruvs_commerce import DemoSubscription
from app.models.pruvs_billing import (PruvsPlanConfig, PruvsStripeAccount,
    PruvsStripeCheckout, PruvsStripeEvent, PruvsInvoiceEmail)
from app.react_app.auth import current, admin
from app.react_app.admin_reporting import acquisition_rows, day_window, escaped_like
from app.react_app.stripe_tax_policy import catalog_tax_policy
from app.react_app.subscription_schedule import pending_downgrade, cancel_downgrade
from app.react_app.staging_stripe_catalog import ready as stage_catalog_ready, core_diagnostic, core_portal_id, resolve_core_portal
from app.react_app.plan_catalog import PLAN_NAMES, get_plan, plan_catalog, update_plan, credit_costs, update_credit_costs

router = APIRouter(prefix='/api/v1/commerce/billing', tags=['Stripe subscriptions'])
webhook_router = APIRouter(prefix='/api/v1/stripe', tags=['Stripe webhooks'])


def webhook_secret():
    return os.getenv('CORE_STRIPE_WEBHOOK_SECRET') or os.getenv('STRIPE_WEBHOOK_SECRET', '')


def live_mode():
    return os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower() == 'live'


def enabled():
    return os.getenv('PRUVS_STRIPE_ENABLED', 'false').lower() == 'true'


def stripe_sdk(require_enabled=True, timeout=None):
    try:
        import stripe
    except ImportError:
        raise HTTPException(503, 'Stripe SDK is unavailable. Install Python stripe dependency.')
    secret = os.getenv('STRIPE_SECRET_KEY', '')
    if (require_enabled and not enabled()) or not secret or not webhook_secret().startswith('whsec_'):
        raise HTTPException(503, 'Subscription payments are not configured.')
    mode = os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower()
    if mode not in ('test', 'live'):
        raise HTTPException(503, 'Invalid Stripe mode.')
    if os.getenv('PRUVS_PLATFORM_COMBINED_STAGING', '').strip().lower() == 'true' and mode != 'test':
        raise HTTPException(503, 'Live Stripe payments are not permitted in staging.')
    if os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', '').strip().lower() == 'true' and mode != 'live':
        raise HTTPException(503, 'Production requires live Stripe mode.')
    if not secret.startswith((f'sk_{mode}_', f'rk_{mode}_')):
        raise HTTPException(503, 'Stripe credentials do not match the selected mode.')
    if timeout is not None:
        return stripe.StripeClient(secret, stripe_version='2026-11-18.endive',
                                   http_client=stripe.RequestsClient(timeout=timeout), max_network_retries=0)
    return stripe.StripeClient(secret, stripe_version='2026-11-18.endive')


def base_url():
    public = os.getenv('PRUVS_PUBLIC_URL', 'https://pruvs.io').rstrip('/')
    parsed = urlparse(public)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path:
        raise HTTPException(503, 'PRUVS_PUBLIC_URL must be a secure site origin.')
    return public


def read(obj, key, default=None):
    return (obj.get(key, default) if hasattr(obj, 'get') else getattr(obj, key, default)) if obj is not None else default


def identifier(obj):
    return obj if isinstance(obj, str) else read(obj, 'id')


def dt(timestamp):
    return datetime.utcfromtimestamp(int(timestamp)) if timestamp else None


def period_end(subscription):
    timestamp = read(subscription, 'current_period_end')
    if not timestamp:
        items = read(read(subscription, 'items'), 'data', []) or []
        timestamp = read(items[0], 'current_period_end') if items else None
    return dt(timestamp)


def stripe_account(db, uid):
    row = db.get(PruvsStripeAccount, uid)
    if not row:
        row = PruvsStripeAccount(user_id=uid)
        db.add(row)
    return row


def changes_enabled():
    staging = os.getenv('PRUVS_PLATFORM_COMBINED_STAGING', '').strip().lower() == 'true'
    production = os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', '').strip().lower() == 'true'
    return ((staging, production, live_mode()) in ((True, False, False), (False, True, True))
            and stage_catalog_ready('core'))


def _temporary_lookup_error(exc):
    return (isinstance(exc,(TimeoutError,ConnectionError))
            or type(exc).__name__=='APIConnectionError'
            or getattr(exc,'http_status',None) in (408,500,502,503,504))


def _read_subscription(client,subscription_id):
    # Retries are limited to this read, never to a checkout or plan update.
    import time
    for attempt in range(2):
        try:
            sub=client.v1.subscriptions.retrieve(subscription_id,{'expand':['latest_invoice']})
            return sub if isinstance(sub,dict) else sub.to_dict()
        except Exception as exc:
            if attempt or not _temporary_lookup_error(exc):
                raise
            time.sleep(0.25)


def billing_snapshot(db, uid):
    row = db.get(PruvsStripeAccount, uid)
    current_price=None
    pending_change=None
    scheduled_downgrade=None
    invoice_url=None
    state='not_required'
    if row and row.subscription_id and row.status not in ('none','canceled','incomplete_expired'):
        state='review'
        if row.customer_id and enabled():
            try:
                # The subscription already contains its price. Read the invoice in
                # the same request to avoid mixing data from separate renewals.
                api=stripe_sdk(require_enabled=False, timeout=4)
                sub=_read_subscription(api,row.subscription_id)
                if (identifier(sub)!=row.subscription_id or identifier(read(sub,'customer'))!=row.customer_id
                        or read(sub,'livemode') is not live_mode()):
                    raise ValueError('Unverified subscription')
                pending_change=bool(read(sub,'schedule') or read(sub,'pending_update'))
                scheduled_downgrade=pending_downgrade(api,sub,'core')
                items=read(read(sub,'items'),'data',[]) or []
                item=items[0] if len(items)==1 else None
                price=read(item,'price')
                if price and identifier(price)==row.price_id:
                    recurring=read(price,'recurring')
                    current_price={'price_minor':read(price,'unit_amount'),'currency':read(price,'currency'),
                                   'interval':read(recurring,'interval'),'interval_count':read(recurring,'interval_count')}
                invoice=read(sub,'latest_invoice')
                linked=bool(identifier(invoice) and read(invoice,'livemode') is live_mode()
                            and identifier(read(invoice,'customer'))==row.customer_id
                            and _invoice_subscription_id(invoice)==row.subscription_id)
                if linked and read(invoice,'status')=='open':
                    invoice_url=_stripe_https(read(invoice,'hosted_invoice_url'))
                    state='payment_required'
                elif pending_change or read(sub,'cancel_at') or read(sub,'cancel_at_period_end') or read(sub,'pause_collection'):
                    state='restricted'
                elif (linked and read(invoice,'status')=='paid' and read(invoice,'amount_remaining')==0
                      and not read(invoice,'paid_out_of_band') and read(sub,'status')=='active'
                      and read(sub,'collection_method')=='charge_automatically'
                      and identifier(price) and read(item,'quantity')==1 and not read(read(sub,'items'),'has_more')
                      and period_end(sub) and period_end(sub)>datetime.utcnow()):
                    if row.current_period_end and period_end(sub)<row.current_period_end:
                        state='review'
                    elif (identifier(price)!=row.price_id or row.status!='active' or row.cancel_at_period_end
                          or period_end(sub)!=row.current_period_end):
                        state='reconcile'
                    else:
                        state='verified' if changes_enabled() else 'restricted'
            except Exception as exc:
                import logging
                state='unavailable' if _temporary_lookup_error(exc) else 'review'
                logging.getLogger('pruvs.billing').warning('Subscription verification %s (%s)', state, type(exc).__name__)
    return {
        'verification_status':state,
        'can_change_plan':state=='verified',
        'pending_invoice_url':invoice_url,
        'current_price_id': row.price_id if row else None,
        'current_price':current_price,'pending_change':pending_change,'scheduled_downgrade':scheduled_downgrade,
        'payment_available': enabled() and stage_catalog_ready('core') and bool(os.getenv('STRIPE_SECRET_KEY')) and bool(webhook_secret()),
        'mode': os.getenv('PRUVS_STRIPE_MODE', 'test'),
        'status': row.status if row else 'none',
        'plan': row.plan if row else None,
        'cancel_at_period_end': bool(row.cancel_at_period_end) if row else False,
        'period_end': row.current_period_end.isoformat() + 'Z' if row and row.current_period_end else None,
        'has_subscription': bool(row and row.subscription_id),
        'has_customer': bool(row and row.customer_id),
    }


@router.post('/checkout')
def checkout(body: dict, identity=Depends(current), db=Depends(get_db)):
    if not stage_catalog_ready('core'):
        raise HTTPException(503,'Staging Stripe catalog verification is pending.')
    stripe = stripe_sdk()
    plan_key = str(body.get('plan', '')).strip().lower()
    if plan_key == 'pro': plan_key = 'business'
    if plan_key not in ('plus', 'business'):
        raise HTTPException(422, 'Choose Plus or Pro.')
    policy = catalog_tax_policy(stripe)
    plan = get_plan(db, plan_key)
    if not plan['stripe_ready']:
        raise HTTPException(409, 'This plan is not published to Stripe yet.')
    from app.react_app.staging_stripe_catalog import verify_price
    live = os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower() == 'live'
    try:
        verify_price(stripe, plan['stripe_price_id'], 'core', plan_key, plan['price_minor'],
                     plan['interval'], plan['interval_count'], plan['currency'], live=live)
    except Exception as error:
        raise HTTPException(409, 'Stripe price verification failed. Contact Pruvs support.') from error
    uid = identity[0].id
    db.query(User).filter_by(id=uid).with_for_update().first()
    existing = db.get(PruvsStripeAccount, uid, populate_existing=True)
    if existing and existing.subscription_id and existing.status not in ('canceled', 'incomplete_expired', 'none'):
        raise HTTPException(409, 'Manage or cancel your existing paid subscription first.')
    if not identity[0].email or not identity[0].is_email_verified:
        raise HTTPException(403, 'Verify your email address before subscribing.')
    kwargs = {
        'mode': 'subscription',
        'locale':'ro' if body.get('language')=='ro' else 'en',
        'automatic_tax': {'enabled': policy['automatic_tax']},
        'integration_identifier': 'pruvs_membership_qnvkthmz',
        'line_items': [{'price': plan['stripe_price_id'], 'quantity': 1}],
        'client_reference_id': str(uid),
        'billing_address_collection': 'required',
        'success_url': base_url() + '/account?stripe=success&session_id={CHECKOUT_SESSION_ID}#membership',
        'cancel_url': base_url() + '/account?stripe=cancelled#membership',
        'metadata': {'pruvs_app':'core', 'pruvs_user_id': str(uid), 'pruvs_plan': plan_key},
        'subscription_data': {'metadata': {'pruvs_app':'core','pruvs_user_id': str(uid), 'pruvs_plan': plan_key}},
        'customer_update': {'address': 'auto', 'name': 'auto'} if existing and existing.customer_id else None,
    }
    kwargs = {key: value for key, value in kwargs.items() if value is not None}
    if existing and existing.customer_id:
        kwargs['customer'] = existing.customer_id
    else:
        kwargs['customer_email'] = identity[0].email
    from app.react_app.checkout_attempt import start_or_resume
    return start_or_resume(db, stripe, uid, kwargs, 'live' if live else 'test')


@router.post('/recover')
def recover_payment(identity=Depends(current), db=Depends(get_db)):
    """Resume only an existing checkout or reconcile a Stripe-confirmed invoice."""
    from app.models.pruvs_billing import PruvsCheckoutAttempt
    from app.react_app.checkout_attempt import bind_session
    from app.react_app.payment_recovery import recover
    uid=identity[0].id
    stripe=stripe_sdk(timeout=6)
    try:
        db.query(User).filter_by(id=uid).with_for_update().one()
        account=db.get(PruvsStripeAccount,uid,populate_existing=True)
        attempt=db.get(PruvsCheckoutAttempt,uid,populate_existing=True)

        def reconcile(sub, invoice):
            if not account or account.subscription_id!=sub['id']:
                if _match_user(db,sub)!=uid:
                    return None
            if (account and account.subscription_id==sub['id'] and account.current_period_end
                    and period_end(sub) and period_end(sub)<account.current_period_end):
                return None
            return _sync_paid(db,sub,stripe,invoice)

        result=recover(stripe.v1,uid,live_mode(),account,attempt,
                       lambda session:bind_session(db,attempt,session),
                       _invoice_subscription_id,reconcile)
        if result['state']=='review':
            db.rollback()
        else:
            db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(503,'Could not verify payment. Check again before paying.') from exc


@router.post('/change-plan')
def change_plan(body:dict, identity=Depends(current), db=Depends(get_db)):
    if not changes_enabled():
        raise HTTPException(503,'Subscription change setup is pending.')
    stripe=stripe_sdk()
    key=str(body.get('plan','')).strip().lower()
    if key=='pro':key='business'
    if key not in ('plus','business'):
        raise HTTPException(422,'Choose Plus or Pro.')
    uid=identity[0].id
    db.query(User).filter_by(id=uid).with_for_update().one()
    row=subscribed(identity,db)
    offer=get_plan(db,key)
    if row.status!='active' or not row.customer_id or not offer['stripe_ready']:
        raise HTTPException(409,'An active subscription and published target plan are required.')
    if row.plan not in ('plus','business') or row.plan==key or row.price_id==offer['stripe_price_id']:
        raise HTTPException(409,'Choose a different paid plan.')
    from app.react_app.staging_stripe_catalog import verify_price
    from app.react_app.plan_change import prepare
    try:
        verify_price(stripe,offer['stripe_price_id'],'core',key,offer['price_minor'],offer['interval'],offer['interval_count'],offer['currency'],live=live_mode())
        sub=stripe.v1.subscriptions.retrieve(row.subscription_id)
        return prepare(stripe,row,sub,offer,live_mode(),db,body)
    except HTTPException:
        raise
    except Exception as exc:
        import logging
        logging.getLogger('pruvs.billing').warning('Stripe plan change failed: %s code=%s param=%s',type(exc).__name__,getattr(exc,'code',None),getattr(exc,'param',None))
        raise HTTPException(502,'Unable to verify the plan change. Refresh billing before retrying.') from exc


def subscribed(identity, db):
    row = db.get(PruvsStripeAccount, identity[0].id)
    if not row or not row.subscription_id or row.status in ('none','canceled','incomplete_expired'):
        raise HTTPException(409, 'No active Stripe subscription to manage.')
    return row


@router.post('/cancel-downgrade')
def cancel_scheduled_downgrade(identity=Depends(current),db=Depends(get_db)):
    stripe=stripe_sdk()
    row=subscribed(identity,db)
    try:
        sub=stripe.v1.subscriptions.retrieve(row.subscription_id)
        if identifier(read(sub,'customer'))!=row.customer_id or identifier(sub)!=row.subscription_id or read(sub,'livemode') is not live_mode():
            raise HTTPException(409,'Subscription ownership could not be verified.')
        return cancel_downgrade(stripe,sub,'core')
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Unable to cancel the scheduled downgrade. Refresh billing.')


@router.post('/cancel')
def cancel(identity=Depends(current), db=Depends(get_db)):
    stripe = stripe_sdk()
    row = subscribed(identity, db)
    if row.cancel_at_period_end:
        return {'ok': True, 'cancel_at_period_end': True}
    try:
        current_sub=stripe.v1.subscriptions.retrieve(row.subscription_id)
        if read(current_sub,'schedule'):
            raise HTTPException(409,'Cancel the scheduled downgrade before switching to Free.')
        subscription = stripe.v1.subscriptions.update(row.subscription_id, {'cancel_at_period_end': True})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, 'Unable to schedule cancellation. Try again.')
    row.cancel_at_period_end = bool(read(subscription, 'cancel_at_period_end'))
    # Cancellation does not establish a newly paid billing period.
    db.commit()
    return {'ok': True, 'cancel_at_period_end': row.cancel_at_period_end,
            'period_end': row.current_period_end.isoformat() + 'Z' if row.current_period_end else None}


@router.post('/resume')
def resume(identity=Depends(current), db=Depends(get_db)):
    stripe = stripe_sdk()
    row = subscribed(identity, db)
    if not row.cancel_at_period_end:
        return {'ok': True, 'cancel_at_period_end': False}
    try:
        subscription = stripe.v1.subscriptions.update(row.subscription_id, {'cancel_at_period_end': False})
    except Exception:
        raise HTTPException(502, 'Unable to resume renewal. Your plan may have expired.')
    row.cancel_at_period_end = bool(read(subscription, 'cancel_at_period_end'))
    db.commit()
    return {'ok': True, 'cancel_at_period_end': row.cancel_at_period_end}


def payment_portal_id(stripe):
    # A default portal with price updates would bypass the paid change controls.
    if not live_mode():
        return core_portal_id() or resolve_core_portal(stripe)
    api=stripe.v1.billing_portal.configurations
    def allowed(config):
        features=read(config,'features')
        cancel=read(features,'subscription_cancel')
        return (read(config,'active') is True and read(config,'livemode') is True
                and read(read(features,'subscription_update'),'enabled') is False
                and read(read(features,'payment_method_update'),'enabled') is True
                and (read(cancel,'enabled') is False or read(cancel,'mode')=='at_period_end'))
    configured=(os.getenv('CORE_STRIPE_PORTAL_CONFIG_ID') or os.getenv('STRIPE_PORTAL_CONFIG_ID','')).strip()
    if configured.startswith('bpc_'):
        configured_portal=api.retrieve(configured)
        if identifier(configured_portal)==configured and allowed(configured_portal):
            return configured
    page=api.list({'active':True,'limit':100})
    candidates=[identifier(c) for c in read(page,'data',[]) if read(c,'name')=='Pruvs Core RON' and allowed(c)]
    if read(page,'has_more') or len(candidates)!=1 or not candidates[0]:
        raise ValueError('Core payment portal not uniquely verified')
    return candidates[0]


@router.post('/portal')
def portal(body:dict, identity=Depends(current), db=Depends(get_db)):
    stripe = stripe_sdk()
    row = db.get(PruvsStripeAccount, identity[0].id)
    if not row or not row.customer_id:
        raise HTTPException(409, 'There is no billing customer on this account.')
    try:
        params = {'customer': row.customer_id, 'locale':'ro' if body.get('language')=='ro' else 'en', 'return_url': base_url()+'/account#membership'}
        params['configuration'] = payment_portal_id(stripe)
        session = stripe.v1.billing_portal.sessions.create(params)
    except Exception:
        raise HTTPException(502, 'Billing portal is not yet configured in Stripe.')
    return {'url': read(session,'url')}


@router.get('/invoices')
def invoices(identity=Depends(current), db=Depends(get_db)):
    stripe = stripe_sdk()
    row = db.get(PruvsStripeAccount, identity[0].id)
    if not row or not row.customer_id:
        return []
    try:
        result = stripe.v1.invoices.list({'customer': row.customer_id, 'limit': 20})
    except Exception:
        raise HTTPException(502, 'Cannot load invoices right now.')
    return [{'id': read(inv,'id'), 'status': read(inv,'status'),
             'created': dt(read(inv,'created')).isoformat()+'Z' if read(inv,'created') else None,
             'total_minor': read(inv,'total',0), 'currency': read(inv,'currency'),
             'invoice_url': read(inv,'hosted_invoice_url'), 'pdf_url': read(inv,'invoice_pdf')}
            for inv in read(result,'data',[]) or []]


@router.get('/admin/readiness')
def stripe_readiness(identity=Depends(admin),db=Depends(get_db)):
    """Read-only API probe, including while customer checkout is disabled."""
    mode = os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower()
    result = {
        'mode': mode, 'payments_enabled': enabled(),
        'api_key_present': bool(os.getenv('STRIPE_SECRET_KEY')),
        'webhook_secret_present': webhook_secret().startswith('whsec_'),
        'api_connected': False, 'mode_verified': False,
        'email_sender_configured': bool(os.getenv('RESEND_API_KEY') and os.getenv('PRUVS_INVOICE_FROM_EMAIL')),
        'owner_copy_configured': bool(os.getenv('STRIPE_OWNER_EMAIL', '').strip()),
        'tax_policy': os.getenv('STRIPE_TAX_POLICY','unconfigured'),
        'catalog_verified':stage_catalog_ready('core'),
        'catalog_diagnostic':core_diagnostic(),
        'portal_verified':bool(core_portal_id()),
        'plans':[{k:v for k,v in p.items() if k in ('key','price_minor','currency','interval','interval_count','ocr_allowance','expense_reports','stripe_ready')} for p in plan_catalog(db).values()],
    }
    try:
        client = stripe_sdk(require_enabled=False)
        balance = client.v1.balance.retrieve()
        result['api_connected'] = True
        result['mode_verified'] = read(balance, 'livemode') is (mode == 'live')
        if result['mode_verified']:
            try:
                result['portal_verified']=bool(payment_portal_id(client))
            except Exception:
                result['portal_verified']=False
    except Exception:
        result['message'] = 'Unable to verify Stripe API; check key, Balance read permission and environment.'
    return result


@router.get('/admin/subscriptions')
def admin_subscriptions(
    days: Literal['7', '30', '90'] = '30', q: str = Query('', max_length=120),
    plan: Literal['', 'plus', 'business'] = '', status: str = Query('', max_length=32),
    focus: Literal['', 'renewing', 'ending', 'attention', 'active', 'discrepancies'] = '',
    offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
    identity=Depends(admin), db=Depends(get_db),
):
    account = PruvsStripeAccount
    now = datetime.utcnow()
    renewal_cutoff = now + timedelta(days=7)
    linked = account.subscription_id.is_not(None)
    active = (account.status.in_(('active', 'trialing')) & account.paid_at.is_not(None)
              & (account.current_period_end > now))
    renewing = active & account.cancel_at_period_end.is_(False) & (account.current_period_end <= renewal_cutoff)
    ending = (account.current_period_end > now) & account.cancel_at_period_end.is_(True)
    attention = account.status.in_(('past_due', 'unpaid', 'incomplete', 'paused'))
    # Compare local records in SQL before pagination. A live provider lookup is
    # reserved for the explicit per-account admin check.
    access = DemoSubscription
    eligible = active & (account.status == 'active') & access.status.is_distinct_from('admin_assigned')
    missing = eligible & access.status.is_distinct_from('stripe_paid')
    paid_access = eligible & (access.status == 'stripe_paid')
    wrong_plan = paid_access & access.plan.is_distinct_from(account.plan)
    wrong_end = paid_access & access.expires_at.is_distinct_from(account.current_period_end)
    discrepancies = missing | wrong_plan | wrong_end
    base = db.query(account).filter(linked)
    distribution = base.with_entities(account.plan, account.status, func.count()).group_by(
        account.plan, account.status).order_by(account.status, account.plan).all()
    start, _ = day_window(int(days))
    snapshot = {
        'linked': sum(row[2] for row in distribution),
        'discrepancies': base.outerjoin(access, access.user_id == account.user_id).filter(discrepancies).count(),
        'active': base.filter(active).count(), 'renewing': base.filter(renewing).count(),
        'ending': base.filter(ending).count(), 'attention': base.filter(attention).count(),
        'checkouts': db.query(PruvsStripeCheckout).filter(PruvsStripeCheckout.created_at >= start).count(),
    }
    query = (db.query(account, User.name, User.email, missing, wrong_plan, wrong_end)
             .outerjoin(User, User.id == account.user_id)
             .outerjoin(access, access.user_id == account.user_id).filter(linked))
    if q.strip():
        needle = '%' + escaped_like(q.strip()) + '%'
        query = query.filter(or_(User.name.ilike(needle, escape='\\'), User.email.ilike(needle, escape='\\'),
                                 cast(account.user_id, String).ilike(needle, escape='\\')))
    if plan:
        query = query.filter(account.plan == plan)
    if status:
        query = query.filter(account.status == status)
    if focus:
        query = query.filter({'renewing': renewing, 'ending': ending, 'attention': attention, 'active': active,
                              'discrepancies': discrepancies}[focus])
    rows = query.order_by(account.updated_at.desc(), account.user_id).offset(offset).limit(limit)
    return {
        'summary': snapshot,
        'distribution': [{'plan': p, 'status': state, 'count': count} for p, state, count in distribution],
        'total': query.count(),
        'rows': [{'user_id': row.user_id, 'name': name, 'email': email, 'plan': row.plan,
                  'local_differences': [key for key, differs in (('access', no_access), ('plan', plan_diff),
                                                                 ('expiry', expiry_diff)) if differs],
                  'status': row.status, 'last_payment_verified': row.paid_at,
                  'period_end': row.current_period_end, 'cancel_at_period_end': row.cancel_at_period_end}
                 for row, name, email, no_access, plan_diff, expiry_diff in rows],
    }


@router.get('/admin/subscriptions/{user_id}/check')
def check_subscription(user_id: int, identity=Depends(admin), db=Depends(get_db)):
    """Read one linked account on demand. No payment actions or entitlement writes."""
    row = db.get(PruvsStripeAccount, user_id)
    if not row or not row.subscription_id:
        raise HTTPException(404, 'No linked subscription.')
    snapshot = billing_snapshot(db, user_id)
    result = snapshot['verification_status']
    differences = []
    if result == 'verified':
        access = db.get(DemoSubscription, user_id)
        if access and access.status == 'admin_assigned':
            result = 'override'
        elif not access or access.status != 'stripe_paid':
            differences.append('access')
        else:
            if access.plan != row.plan:
                differences.append('plan')
            if access.expires_at != row.current_period_end:
                differences.append('expiry')
        if differences:
            result = 'mismatch'
    # Never forward the customer-facing invoice URL, provider identifiers or payloads.
    return {'state': result, 'differences': differences,
            'checked_at': datetime.utcnow().isoformat() + 'Z'}


@router.get('/admin/subscription-acquisitions')
def admin_subscription_acquisitions(days: Literal['7', '30', '90'] = '30',
                                    identity=Depends(admin), db=Depends(get_db)):
    """Read paid acquisition invoices from the configured environment."""
    mode = os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower()
    staging = os.getenv('PRUVS_PLATFORM_COMBINED_STAGING', '').lower() == 'true'
    production = os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', '').lower() == 'true'
    if (staging, production, mode) not in ((True, False, 'test'), (False, True, 'live')):
        raise HTTPException(503, 'Stripe reporting is unavailable for this environment.')
    start, dates = day_window(int(days))
    account = PruvsStripeAccount
    linked = {row.subscription_id: row for row in db.query(account).filter(
        account.subscription_id.is_not(None), account.customer_id.is_not(None))}
    if not linked:
        return {'dates': dates, 'rows': [], 'truncated': False}
    params = {'created': {'gte': int(start.replace(tzinfo=timezone.utc).timestamp())},
              'status': 'paid', 'limit': 100}
    invoices = []
    has_more = False
    try:
        stripe = stripe_sdk(require_enabled=False, timeout=8)
        for _ in range(3):
            page = stripe.v1.invoices.list(params)
            items = read(page, 'data', []) or []
            invoices.extend(items)
            has_more = bool(read(page, 'has_more'))
            if not has_more or not items or not identifier(items[-1]):
                break
            params['starting_after'] = identifier(items[-1])
    except Exception as error:
        raise HTTPException(503, 'Stripe acquisition history is unavailable. Check invoice read access.') from error
    rows = acquisition_rows(invoices, linked, _invoice_subscription_id, read, identifier, dt, start, live=production)
    return {'dates': dates, 'rows': rows, 'truncated': has_more}


@router.get('/admin/finance')
def stripe_finance(identity=Depends(admin), db=Depends(get_db)):
    """Read-only consolidated sandbox view; never equate Stripe balance to accounting profit."""
    from collections import defaultdict
    from datetime import timedelta, timezone
    from sqlalchemy import func
    if os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower() != 'true' or os.getenv('PRUVS_STRIPE_MODE','test').lower() != 'test':
        raise HTTPException(503,'Consolidated financial preview is sandbox-only.')
    core = db.query(PruvsStripeAccount.plan, PruvsStripeAccount.status, func.count()).group_by(
        PruvsStripeAccount.plan,PruvsStripeAccount.status).all()
    result = {'core_subscriptions':[{'plan':PLAN_NAMES.get(p,p),'status':s,'count':n} for p,s,n in core],
              'business_subscriptions':[], 'business_available':False,
              'transactions':[], 'payouts':[], 'daily_totals':[], 'truncated':False,
              'stripe_available':False,'mode':'sandbox','period_days':30}
    # Each session uses its own application's database role. Read-only platform
    # administration is the sole cross-application reporting boundary.
    try:
        from business.db import SessionLocal as BusinessSession
        from business.billing_models import BusinessBillingAccount, BusinessBillingInvoice
        with BusinessSession()() as merchant_db:
            counts=merchant_db.query(BusinessBillingAccount.plan,BusinessBillingAccount.status,func.count()).group_by(
                BusinessBillingAccount.plan,BusinessBillingAccount.status).all()
            result['business_subscriptions']=[{'plan':p,'status':s,'count':n} for p,s,n in counts]
            result['business_available']=True
    except Exception:
        pass
    try:
        stripe = stripe_sdk(require_enabled=False)
        since=int((datetime.now(timezone.utc)-timedelta(days=30)).timestamp())
        page = stripe.v1.balance_transactions.list({'created':{'gte':since},'limit':100})
        totals=defaultdict(lambda:{'gross_payments_minor':0,'refunds_minor':0,'transaction_fees_minor':0,'separate_stripe_fees_minor':0})
        for item in read(page,'data',[]) or []:
            kind=read(item,'type','unknown')
            currency=read(item,'currency','unknown')
            amount=int(read(item,'amount',0));fee=int(read(item,'fee',0))
            when=dt(read(item,'created'))
            result['transactions'].append({'id':identifier(item),'date':when.isoformat()+'Z' if when else None,
                'type':kind,'currency':currency,'amount_minor':amount,'fee_minor':fee,
                'net_minor':int(read(item,'net',0)),'status':read(item,'status')})
            day=when.date().isoformat() if when else 'unknown'
            entry=totals[(day,currency)]
            if kind in ('charge','payment'):
                entry['gross_payments_minor']+=amount
            if kind in ('refund','payment_refund'):
                entry['refunds_minor']+=amount
            if kind in ('stripe_fee','stripe_fx_fee','tax_fee'):
                entry['separate_stripe_fees_minor']+=amount
            entry['transaction_fees_minor']+=fee
        result['daily_totals']=[dict(date=day,currency=currency,**values) for (day,currency),values in sorted(totals.items())]
        payouts=stripe.v1.payouts.list({'created':{'gte':since},'limit':100})
        result['payouts']=[{'id':identifier(p),'amount_minor':read(p,'amount'),'currency':read(p,'currency'),
                           'status':read(p,'status'),'arrival_date':dt(read(p,'arrival_date'))}
                           for p in read(payouts,'data',[]) or []]
        result['truncated']=bool(read(page,'has_more') or read(payouts,'has_more'))
        result['stripe_available']=True
    except Exception:
        result['message']='Stripe financial data is unavailable. Verify Balance transactions and Payouts read permissions.'
    return result


@router.get('/admin/plans')
def all_plans(identity=Depends(admin), db=Depends(get_db)):
    return plan_catalog(db)


@router.put('/admin/plans/{key}')
def edit_plan(key: str, body: dict, identity=Depends(admin), db=Depends(get_db)):
    return update_plan(db, key, body, identity[0].id)


@router.get('/admin/pc-costs')
def admin_pc_costs(identity=Depends(admin), db=Depends(get_db)):
    return credit_costs(db)


@router.put('/admin/pc-costs')
def admin_update_pc_costs(body:dict, identity=Depends(admin), db=Depends(get_db)):
    return update_credit_costs(db,body,identity[0].id)


@router.post('/admin/plans/{key}/publish')
def publish_plan(key: str, body: dict, identity=Depends(admin), db=Depends(get_db)):
    """Create a new Stripe Price for this exact DB version, never rewrite live subscriptions."""
    if key not in ('plus','business'):
        raise HTTPException(422, 'Only paid plans can be published.')
    stripe = stripe_sdk(require_enabled=False)
    policy = catalog_tax_policy(stripe)
    row = db.query(PruvsPlanConfig).filter_by(key=key).with_for_update().first()
    if row is None:
        raise HTTPException(409, 'Save this plan in Admin before publishing to Stripe.')
    if int(body.get('version', -1)) != row.version:
        raise HTTPException(409, 'Plan was edited; refresh before publishing.')
    product_id = row.stripe_product_id
    price_id = row.stripe_price_id
    try:
        if not product_id:
            product = stripe.v1.products.create({'name': 'Pruvs Core '+get_plan(db,key)['name'],
                  'description': row.description, 'metadata': {'pruvs_app':'core','pruvs_plan':key},
                  **({'tax_code':policy['tax_code']} if policy['tax_code'] else {})},
                  {'idempotency_key': f'pruvs-{key}-product'})
            product_id = identifier(product)
        else:
            stripe.v1.products.update(product_id, {'name': 'Pruvs Core '+PLAN_NAMES[key],
                    'description': row.description,'metadata':{'pruvs_app':'core','pruvs_plan':key},
                    **({'tax_code':policy['tax_code']} if policy['tax_code'] else {})})
        if not price_id:
            price = stripe.v1.prices.create({'product': product_id, 'currency': row.currency,
                        'unit_amount': row.price_minor,'tax_behavior':policy['tax_behavior'],
                        'recurring': {'interval':row.interval,'interval_count':row.interval_count},
                        'metadata': {'pruvs_app':'core','pruvs_plan':key,'catalog_version':str(row.version)}},
                        {'idempotency_key': f'pruvs-{key}-v{row.version}-price'})
            price_id = identifier(price)
    except Exception:
        db.rollback()
        raise HTTPException(502, 'Stripe could not publish or synchronize this plan.')
    if os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower()=='true':
        from app.react_app.staging_stripe_catalog import verify_price, mark_core_price_verified
        try:
            verify_price(stripe,price_id,'core',key,row.price_minor,row.interval,row.interval_count,row.currency)
        except Exception:
            db.rollback()
            raise HTTPException(409,'Published Stripe price does not match the catalog. Attach a verified price.')
        mark_core_price_verified(key,price_id)
    row.stripe_product_id = product_id
    row.stripe_price_id = price_id
    db.commit()
    return get_plan(db, key)


@router.post('/admin/plans/{key}/attach-price')
def attach_price(key: str, body: dict, identity=Depends(admin), db=Depends(get_db)):
    """Bind a pre-existing Stripe recurring Price to Pruvs after verifying all fields."""
    stripe = stripe_sdk(require_enabled=False)
    policy = catalog_tax_policy(stripe)
    if key not in ('plus', 'business'):
        raise HTTPException(422, 'Only paid plans can accept Stripe prices.')
    row = db.query(PruvsPlanConfig).filter_by(key=key).with_for_update().first()
    if row is None:
        raise HTTPException(409, 'Save this plan before attaching a Stripe price.')
    price_id = str(body.get('price_id','')).strip()
    if not price_id.startswith('price_') or int(body.get('version',-1)) != row.version:
        raise HTTPException(422, 'Provide a valid Stripe Price ID and current version.')
    try:
        p = stripe.v1.prices.retrieve(price_id, {'expand':['product']})
    except Exception:
        raise HTTPException(422, 'Stripe Price not found in the configured account.')
    recurring = read(p,'recurring')
    product=read(p,'product'); meta=read(product,'metadata',{})
    if (read(p,'livemode') is not (os.getenv('PRUVS_STRIPE_MODE','test').lower()=='live') or
        read(meta,'pruvs_app')!='core' or read(meta,'pruvs_plan')!=key or
        read(p,'tax_behavior')!=policy['tax_behavior'] or
        (policy['tax_code'] and read(product,'tax_code')!=policy['tax_code']) or
        not read(p,'active') or read(p,'type')!='recurring' or
        int(read(p,'unit_amount',-1)) != row.price_minor or read(p,'currency') != row.currency or
        read(recurring,'interval') != row.interval or int(read(recurring,'interval_count',1))!=row.interval_count):
        raise HTTPException(422, 'Stripe Price must match currency, amount and billing interval exactly.')
    row.stripe_price_id = price_id
    row.stripe_product_id = identifier(read(p,'product'))
    db.commit()
    from app.react_app.staging_stripe_catalog import mark_core_price_verified
    mark_core_price_verified(key,price_id)
    return get_plan(db, key)


def _invoice_subscription_id(invoice):
    subscription_id = identifier(read(invoice,'subscription'))
    if subscription_id:
        return subscription_id
    parent = read(invoice, 'parent')
    sid = identifier(read(read(parent,'subscription_details'), 'subscription'))
    if sid:return sid
    lines = read(read(invoice, 'lines'),'data',[]) or []
    for line in lines:
        details = read(read(line,'parent'),'subscription_item_details')
        sid = identifier(read(details,'subscription'))
        if sid:return sid
    return None


def _match_user(db, subscription):
    """Subscription metadata was set only by authenticated Pruvs Checkout."""
    metadata = read(subscription, 'metadata') or {}
    try:
        uid = int(read(metadata, 'pruvs_user_id'))
    except (ValueError, TypeError):
        return None
    if uid <= 0 or not db.get(User,uid):
        return None
    plan = str(read(metadata, 'pruvs_plan',''))
    if plan not in ('plus','business'):
        return None
    return uid


def _sync_paid(db, subscription, stripe, invoice=None):
    existing=db.query(PruvsStripeAccount).filter_by(subscription_id=identifier(subscription)).first()
    uid = existing.user_id if existing else _match_user(db, subscription)
    if not uid:
        return None
    sub_id = identifier(subscription)
    customer_id = identifier(read(subscription, 'customer'))
    if not sub_id or not customer_id:
        return None
    if (not invoice or not identifier(invoice) or _invoice_subscription_id(invoice)!=sub_id
            or identifier(read(invoice,'customer'))!=customer_id
            or read(invoice,'amount_remaining',0)!=0 or read(invoice,'paid_out_of_band')
            or read(invoice,'livemode',live_mode()) is not live_mode()
            or read(subscription,'livemode',live_mode()) is not live_mode()):
        return None
    # A Checkout request for this user and plan must exist. No arbitrary
    # subscription to the Stripe account can grant Pruvs entitlements.
    plan = read(read(subscription,'metadata'), 'pruvs_plan')
    db.query(User).filter_by(id=uid).with_for_update().first()
    previous=db.get(PruvsStripeAccount,uid)
    if previous is not None:
        db.refresh(previous)  # Reload any identity-map entry after acquiring the user lock.
    checkout=None
    if not (previous and previous.subscription_id==sub_id):
        sessions=stripe.v1.checkout.sessions.list({'subscription':sub_id,'limit':100})
        for session in read(sessions,'data',[]) or []:
            if identifier(read(session,'customer'))!=customer_id or str(read(session,'client_reference_id'))!=str(uid):
                continue
            candidate=db.get(PruvsStripeCheckout,identifier(session))
            if candidate is None and read(read(session,'metadata'),'pruvs_attempt'):
                from app.models.pruvs_billing import PruvsCheckoutAttempt
                from app.react_app.checkout_attempt import bind_session
                attempt = db.get(PruvsCheckoutAttempt, uid)
                if attempt and attempt.attempt_key == read(read(session,'metadata'),'pruvs_attempt'):
                    candidate = bind_session(db, attempt, session)
            if candidate and candidate.user_id==uid and candidate.plan==plan and candidate.customer_id in (None,customer_id):
                checkout=candidate
                break
        if checkout is None:
            return None
    if previous and previous.customer_id and previous.customer_id != customer_id:
        return None
    if previous and previous.subscription_id and previous.subscription_id != sub_id and previous.status not in ('canceled','none','incomplete_expired'):
        return None
    items = read(read(subscription,'items'),'data',[]) or []
    paid_price_id = identifier(read(items[0],'price')) if items else None
    expected_price=checkout.price_id if checkout else previous.price_id
    if len(items)!=1 or read(items[0],'quantity',1)!=1 or not paid_price_id or not period_end(subscription):
        return None
    if identifier(read(subscription,'latest_invoice'))!=identifier(invoice):
        return None
    if (previous and previous.subscription_id==sub_id and previous.current_period_end
            and period_end(subscription)<previous.current_period_end):
        return None
    if checkout:
        if paid_price_id!=expected_price or int(read(invoice,'amount_paid',0) or 0)<=0:
            return None
    else:
        plan=previous.plan
        if paid_price_id!=expected_price:
            if identifier(read(subscription,'latest_invoice'))!=identifier(invoice):
                return None
            lines=read(read(invoice,'lines'),'data',[]) or []
            if read(read(invoice,'lines'),'has_more') or not any(
                (identifier(read(line,'price')) or identifier(read(read(read(line,'pricing'),'price_details'),'price')))==paid_price_id
                and int(read(line,'amount',0))>=0 for line in lines):
                return None
            verified=stripe.v1.prices.retrieve(paid_price_id,{'expand':['product']})
            meta=read(read(verified,'product'),'metadata',{})
            plan=read(meta,'pruvs_plan')
            if (read(verified,'livemode') is not live_mode() or read(meta,'pruvs_app')!='core'
                or plan not in ('plus','business') or read(verified,'currency')!=read(invoice,'currency')):
                return None
    same_period = bool(previous and previous.subscription_id==sub_id and
                       getattr(previous,'current_period_end',None)==period_end(subscription))
    row = previous or stripe_account(db,uid)
    row.customer_id = customer_id
    row.subscription_id = sub_id
    row.plan = plan
    row.price_id = paid_price_id
    row.status = str(read(subscription,'status','active'))
    row.cancel_at_period_end = bool(read(subscription,'cancel_at_period_end',False))
    row.current_period_end = period_end(subscription)
    if not same_period or not getattr(row,'paid_at',None):
        row.paid_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()
    current = db.get(DemoSubscription,uid)
    if current is None:
        current=DemoSubscription(user_id=uid)
        db.add(current)
    # A paid mid-cycle upgrade keeps the original allowance window. The
    # pair distinguishes a verified billing period from legacy activation times.
    keep_period = (same_period and getattr(current,'status',None)=='stripe_paid'
                   and getattr(current,'expires_at',None)==row.current_period_end
                   and getattr(current,'activated_at',None) is not None)
    if not keep_period:
        start=dt(read(items[0],'current_period_start') or read(subscription,'current_period_start'))
        if start and start<row.current_period_end:
            current.activated_at=start
            current.expires_at=row.current_period_end
        else:
            if not same_period or not getattr(current,'activated_at',None):
                current.activated_at=datetime.utcnow()
            current.expires_at=None
    current.plan=plan
    current.status='stripe_paid'
    return uid


def _on_event(db, event, stripe):
    event_type = read(event,'type','')
    data = read(read(event,'data'),'object')
    invoice_for_email = None
    if event_type in ('checkout.session.completed','checkout.session.async_payment_succeeded'):
        # Associate the signed Checkout Session with our previously created DB row.
        row = db.get(PruvsStripeCheckout, identifier(data))
        if row and str(read(data,'client_reference_id'))==str(row.user_id):
            row.customer_id = identifier(read(data,'customer'))
    elif event_type in ('invoice.paid','invoice.payment_succeeded'):
        sid = _invoice_subscription_id(data)
        if sid and int(read(data,'amount_paid',0) or 0)>=0 and read(data,'paid_out_of_band') is not True and (read(data,'status') == 'paid' or (read(data,'status') is None and read(data,'paid') is True)):
            subscription = stripe.v1.subscriptions.retrieve(sid)
            if read(subscription,'status') in ('active','trialing'):
                uid = _sync_paid(db, subscription, stripe, data)
                if uid:
                    user = db.get(User,uid)
                    invoice_id = identifier(data)
                    url = read(data,'hosted_invoice_url')
                    if invoice_id and user and user.email and not db.get(PruvsInvoiceEmail, invoice_id):
                        db.add(PruvsInvoiceEmail(invoice_id=invoice_id,user_id=uid,
                            email=user.email,hosted_invoice_url=url))
                        invoice_for_email = invoice_id
    elif event_type in ('customer.subscription.updated','customer.subscription.deleted'):
        sub_id = identifier(data)
        row = db.query(PruvsStripeAccount).filter_by(subscription_id=sub_id).first()
        if row:
            db.query(User).filter_by(id=row.user_id).with_for_update().one()
            db.refresh(row)
            if row.subscription_id!=sub_id or row.customer_id != identifier(read(data,'customer')):
                return None
            if event_type != 'customer.subscription.deleted':
                data=stripe.v1.subscriptions.retrieve(sub_id)
                if identifier(data)!=sub_id or identifier(read(data,'customer'))!=row.customer_id:
                    return None
            status = read(data,'status')
            if event_type == 'customer.subscription.deleted' or status in ('canceled','incomplete_expired','unpaid'):
                # Unpaid is still a linked Stripe subscription. Keep the checkout
                # guard until cancellation or verified recovery of this subscription.
                unpaid = status == 'unpaid' and event_type != 'customer.subscription.deleted'
                row.status = 'unpaid' if unpaid else 'canceled'
                active = db.get(DemoSubscription,row.user_id)
                if active and active.status=='stripe_paid':
                    active.plan='free'
                    active.status='stripe_unpaid' if unpaid else 'stripe_canceled'
            else:
                row.status = str(status)
                items=read(read(data,'items'),'data',[]) or []
                if status=='active' and len(items)==1 and identifier(read(items[0],'price'))!=row.price_id:
                    latest=identifier(read(data,'latest_invoice'))
                    if latest:
                        invoice=stripe.v1.invoices.retrieve(latest)
                        if read(invoice,'status')=='paid' and read(invoice,'paid_out_of_band') is not True:
                            return _on_event(db,{'type':'invoice.paid','data':{'object':invoice}},stripe)
            row.cancel_at_period_end = bool(read(data,'cancel_at_period_end',False))
            # Only a paid invoice can extend paid-through access.
            row.updated_at = datetime.utcnow()
    elif event_type == 'invoice.payment_failed':
        sid = _invoice_subscription_id(data)
        row = db.query(PruvsStripeAccount).filter_by(subscription_id=sid).with_for_update().first() if sid else None
        if row and row.customer_id and row.customer_id == identifier(read(data,'customer')):
            current_subscription = stripe.v1.subscriptions.retrieve(sid)
            if (read(current_subscription,'status') != 'past_due'
                    or identifier(read(current_subscription,'customer')) != row.customer_id
                    or not identifier(data)
                    or identifier(read(current_subscription,'latest_invoice')) != identifier(data)):
                return None
            row.status = 'past_due'
            row.updated_at = datetime.utcnow()
            # Access through end of already-paid period; account_plan enforces expiry.
    return invoice_for_email


def _stripe_https(url):
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        return None
    return url if not parsed.username and not parsed.password and (parsed.hostname=='stripe.com' or parsed.hostname.endswith('.stripe.com')) else None


def send_invoice_notice(invoice_id):
    """Optional Resend email with Stripe-hosted invoice URL; Stripe handles invoice PDF.

    On failure email remains in outbox so an admin can retry. Stripe dashboard
    must still be configured for invoice/payment email notifications.
    """
    if os.getenv('PRUVS_STRIPE_MODE','test').lower()=='test' and os.getenv('PRUVS_SANDBOX_EMAIL_ENABLED','false').lower()!='true':
        return False
    token = os.getenv('RESEND_API_KEY')
    sender = os.getenv('PRUVS_INVOICE_FROM_EMAIL')
    if not token or not sender:
        return False
    with SessionLocal() as db:
        notice = db.get(PruvsInvoiceEmail, invoice_id)
        if not notice or notice.state=='sent' or notice.attempts>=5:
            return False
        link = _stripe_https(notice.hosted_invoice_url)
        if not link:
            notice.state='error';notice.error='Missing secure Stripe invoice URL.';db.commit();return False
        notice.attempts += 1
        db.commit()
        user = db.get(User, notice.user_id)
        name = (user.name or 'Pruvs customer') if user else 'Pruvs customer'
        message = ('Your Pruvs subscription invoice is ready. '+
                   'View or download the invoice from Stripe using the secure link below.')
        data = {'from':sender,'to':[notice.email],
                'subject':'Your Pruvs subscription invoice',
                'html':f'<p>Hello {html.escape(name)},</p><p>{html.escape(message)}</p>'+
                       f'<p><a href="{html.escape(link,quote=True)}">View invoice</a></p><p>Pruvs — https://pruvs.io</p>'}
        owner = os.getenv('STRIPE_OWNER_EMAIL', '').strip()
        if owner and owner.casefold() != notice.email.casefold():
            data['bcc'] = [owner]
        if os.getenv('PRUVS_STRIPE_MODE', 'test').lower() == 'test':
            data['subject'] = '[SANDBOX] ' + data['subject']
        try:
            result = requests.post('https://api.resend.com/emails',json=data,timeout=12,
                  headers={'Authorization':'Bearer '+token,
                           'Content-Type':'application/json',
                           'Idempotency-Key':'pruvs-invoice-'+invoice_id})
            result.raise_for_status()
        except Exception as error:
            notice.state='error';notice.error='Invoice email delivery failed; check email provider status.'
            db.commit()
            return False
        notice.state='sent';notice.sent_at=datetime.utcnow();notice.error=None
        db.commit()
        return True


@router.get('/admin/invoices/{invoice_id}/reconcile')
def reconcile_invoice(invoice_id:str,identity=Depends(admin),db=Depends(get_db)):
    from app.react_app.invoice_reconciliation import match_invoice
    notice=db.get(PruvsInvoiceEmail,invoice_id)
    account=db.get(PruvsStripeAccount,notice.user_id) if notice else None
    if not notice or not account or not account.customer_id:
        raise HTTPException(404,'Recorded Stripe invoice not found.')
    try:
        stripe=stripe_sdk(require_enabled=False)
        invoice=stripe.v1.invoices.retrieve(invoice_id)
        if identifier(invoice)!=invoice_id or identifier(read(invoice,'customer'))!=account.customer_id:
            raise ValueError('Invoice ownership mismatch')
        return match_invoice(stripe,invoice,read(invoice,'currency'))
    except Exception:
        raise HTTPException(409,'Stripe invoice allocations are not yet fully matchable. Retry or review the payment.')


@router.get('/admin/invoices/{invoice_id}/fiscal-preview')
def admin_fiscal_preview(invoice_id:str, identity=Depends(admin), db=Depends(get_db)):
    from app.react_app.fiscal_preview import fiscal_preview
    notice=db.get(PruvsInvoiceEmail,invoice_id)
    if not notice:
        raise HTTPException(404,'No recorded Pruvs invoice.')
    stripe=stripe_sdk(require_enabled=False)
    try:
        invoice=stripe.v1.invoices.retrieve(invoice_id)
    except Exception:
        raise HTTPException(502,'Stripe invoice could not be retrieved.')
    return fiscal_preview(invoice,'core')


@router.get('/admin/invoice-emails')
def invoice_email_status(identity=Depends(admin), db=Depends(get_db)):
    rows = db.query(PruvsInvoiceEmail).order_by(PruvsInvoiceEmail.invoice_id.desc()).limit(100).all()
    return [{'invoice_id':r.invoice_id,'user_id':r.user_id,'state':r.state,
             'attempts':r.attempts,'error':r.error} for r in rows]


@router.post('/admin/invoice-emails/{invoice_id}/retry')
def retry_invoice(invoice_id:str, identity=Depends(admin), db=Depends(get_db)):
    notice = db.get(PruvsInvoiceEmail,invoice_id)
    if not notice:
        raise HTTPException(404,'Invoice email not found.')
    if notice.state=='sent':
        return {'ok':True,'status':'sent'}
    return {'ok':send_invoice_notice(invoice_id)}


@webhook_router.post('/webhook')
async def webhook(request: Request, db=Depends(get_db)):
    client = stripe_sdk(require_enabled=False)
    import stripe
    body = await request.body()
    if len(body)>1024*1024:
        raise HTTPException(413,'Webhook payload too large.')
    try:
        event = stripe.Webhook.construct_event(
            body, request.headers.get('stripe-signature',''),
            webhook_secret())
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(400,'Invalid Stripe webhook signature.')
    expected_live = os.getenv('PRUVS_STRIPE_MODE', 'test').strip().lower() == 'live'
    if read(event, 'livemode') is not expected_live:
        raise HTTPException(400, 'Stripe webhook mode does not match the configured environment.')
    event_id=identifier(event)
    if not event_id:
        raise HTTPException(400,'Missing Stripe event id.')
    if db.get(PruvsStripeEvent,event_id):
        return {'received':True,'duplicate':True}
    invoice_email = None
    try:
        # Work and event marker commit together; failing work can be safely retried.
        db.add(PruvsStripeEvent(event_id=event_id,event_type=read(event,'type','unknown')))
        db.flush()  # Claim the unique event before processing concurrent retries.
        invoice_email = _on_event(db,event,client)
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(PruvsStripeEvent,event_id):
            return {'received':True,'duplicate':True}
        raise HTTPException(503,'Webhook processing failed; Stripe should retry.')
    except Exception:
        db.rollback()
        raise HTTPException(503,'Webhook processing failed; Stripe should retry.')
    if invoice_email:
        send_invoice_notice(invoice_email)  # best effort; visible in admin retry queue
    return {'received':True}
