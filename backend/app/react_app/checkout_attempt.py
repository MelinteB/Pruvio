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


def resume_session(stripe, session, same_plan):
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
        raise HTTPException(409, 'A checkout for a different plan is still open.')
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
                bind_session(db, attempt, session)
                result = resume_session(stripe, session, saved['line_items'][0]['price'] == price)
                if result:
                    db.commit()
                    return result
            db.delete(attempt)
            db.flush()
        # Pre-migration sessions can still be open or awaiting a paid webhook.
        for prior in db.query(PruvsStripeCheckout).filter_by(user_id=uid):
            result = resume_session(stripe, api.retrieve(prior.session_id), prior.price_id == price)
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
