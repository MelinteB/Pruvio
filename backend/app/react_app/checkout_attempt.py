"""One recoverable Stripe Checkout operation per Core user."""
import json
from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.pruvs_billing import PruvsCheckoutAttempt, PruvsStripeCheckout
from app.models.user import User


def details(resource):
    return resource if isinstance(resource, dict) else resource.to_dict()


def bind_session(db, attempt, session):
    session = details(session)
    params = json.loads(attempt.request_json)
    if ((session.get('metadata') or {}).get('pruvs_attempt') != attempt.attempt_key
            or session.get('client_reference_id') != str(attempt.user_id)
            or session.get('livemode') is not (attempt.mode == 'live')
            or not session.get('id')
            or attempt.session_id not in (None, session['id'])):
        raise ValueError('Stripe Checkout session does not match the saved attempt.')
    attempt.session_id = session['id']
    row = db.get(PruvsStripeCheckout, attempt.session_id)
    if row is None:
        row = PruvsStripeCheckout(session_id=attempt.session_id, user_id=attempt.user_id,
                                  price_id=params['line_items'][0]['price'],
                                  plan=params['metadata']['pruvs_plan'], customer_id=session.get('customer'))
        db.add(row)
        db.flush()
    elif (row.user_id!=attempt.user_id or row.price_id!=params['line_items'][0]['price']):
        raise ValueError('Conflicting checkout ownership or price.')
    return row


def expire_for_switch(stripe, session, previous, mode):
    """Only an authenticated choice of another price can retire this user's checkout."""
    metadata = session.get('metadata') or {}
    uid = str(previous.user_id)
    if (session.get('id') != previous.session_id or session.get('mode') != 'subscription'
            or session.get('livemode') is not (mode == 'live')
            or session.get('payment_status') != 'unpaid' or session.get('subscription')
            or session.get('client_reference_id') != uid
            or metadata.get('pruvs_app') != 'core' or metadata.get('pruvs_user_id') != uid
            or metadata.get('pruvs_plan') != previous.plan
            or (previous.customer_id and session.get('customer') != previous.customer_id)):
        raise HTTPException(409, 'Check the previous payment before starting a new checkout.')
    # Stripe arbitrates a concurrent completion. Never create a replacement
    # after an ambiguous response, even if the previous URL looks cancelled.
    closed = details(stripe.v1.checkout.sessions.expire(previous.session_id))
    if (closed.get('id') != previous.session_id or closed.get('status') != 'expired'
            or closed.get('livemode') is not session['livemode']
            or closed.get('payment_status') != 'unpaid' or closed.get('subscription')):
        raise HTTPException(409, 'Check the previous payment before starting a new checkout.')


def resume_session(stripe, session, same_plan, previous=None, mode=None):
    session = details(session)
    status = session.get('status')
    if status == 'expired':
        return None
    if status == 'complete':
        sid = session.get('subscription')
        if sid and details(stripe.v1.subscriptions.retrieve(sid)).get('status') in ('canceled','incomplete_expired'):
            return None
        raise HTTPException(409, 'Checkout completed. Your subscription is being reconciled.')
    if status != 'open':
        raise ValueError('Unknown Checkout status.')
    if not same_plan:
        if previous is None or mode not in ('test','live'):
            raise HTTPException(409, 'Check the previous payment before starting a new checkout.')
        expire_for_switch(stripe, session, previous, mode)
        return None
    url = session.get('url') or ''
    if not url.startswith('https://'):
        raise ValueError('Missing secure Checkout URL.')
    return {'checkout_url':url, 'session_id':session['id'], 'activation':'after_verified_payment'}


def start_or_resume(db, stripe, uid, params, mode):
    # The caller holds the user's PostgreSQL row lock. After the reservation
    # commit, reacquire it before dispatch so a waiter sees the same operation.
    api = stripe.v1.checkout.sessions
    price = params['line_items'][0]['price']
    try:
        attempt = db.get(PruvsCheckoutAttempt, uid, populate_existing=True)
        checked_id = None
        if attempt:
            if attempt.mode != mode:
                raise HTTPException(409, 'Reconcile the checkout from the previous Stripe environment.')
            saved = json.loads(attempt.request_json)
            if attempt.session_id:
                session = api.retrieve(attempt.session_id)
            elif datetime.utcnow() - attempt.created_at < timedelta(hours=23):
                session = api.create(saved, options={'idempotency_key':attempt.attempt_key})
                # A replay can return the original open response after payment.
                session = api.retrieve(session['id'])
            else:
                from app.react_app.payment_recovery import find_attempt
                session=find_attempt(api,attempt)
                if not session:
                    raise HTTPException(409, 'Previous payment unresolved. Contact support before paying again.')
            if session:
                previous = bind_session(db, attempt, session)
                checked_id = previous.session_id
                result = resume_session(stripe, session, saved['line_items'][0]['price'] == price, previous, mode)
                if result:
                    db.commit()
                    return result
            db.delete(attempt)
            db.flush()
        # Pre-migration sessions can still be open or awaiting a paid webhook.
        for prior in db.query(PruvsStripeCheckout).filter_by(user_id=uid):
            if prior.session_id == checked_id:
                continue
            result = resume_session(stripe, api.retrieve(prior.session_id), prior.price_id == price, prior, mode)
            if result:
                return result
        key = 'core-checkout-' + uuid4().hex
        params['metadata']['pruvs_attempt'] = key
        db.add(PruvsCheckoutAttempt(user_id=uid, attempt_key=key, mode=mode,
                                    request_json=json.dumps(params)))
        db.commit()
        db.query(User).filter_by(id=uid).with_for_update().one()
        attempt = db.get(PruvsCheckoutAttempt, uid, populate_existing=True)
        if (not attempt or attempt.attempt_key != key
                or datetime.utcnow() - attempt.created_at >= timedelta(hours=23)):
            raise HTTPException(409, 'Your checkout has changed. Refresh and retry.')
        session = api.retrieve(attempt.session_id) if attempt.session_id else api.create(
            json.loads(attempt.request_json), options={'idempotency_key':key})
        bind_session(db, attempt, session)
        result = resume_session(stripe, session, True)
        db.commit()
        if result:
            return result
        raise HTTPException(409, 'Your checkout expired. Try again.')
    except HTTPException:
        raise
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, 'Checkout is being prepared. Retry shortly.') from error
    except Exception as error:
        db.rollback()
        raise HTTPException(502, 'Unable to confirm Checkout. Retry to recover your existing attempt.') from error
