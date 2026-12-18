"""One short-lived, account-bound Core price quote and a recoverable Stripe write."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import secrets
import time

from fastapi import HTTPException

from app.models.react_session import ReactChallenge
from app.react_app.subscription_schedule import read, ident, lower_tier, schedule_downgrade

QUOTE = 'core-plan-change'
TTL = 300


def conflict(message):
    raise HTTPException(409, message)


def ts(value):
    if not value:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp())


def quote_key(row):
    return hashlib.sha256(f'{QUOTE}:{row.user_id}'.encode()).hexdigest()


def validate_subscription(stripe, row, sub, offer, live):
    items = read(read(sub, 'items'), 'data', []) or []
    if (ident(sub) != row.subscription_id or read(sub, 'livemode') is not live
            or ident(read(sub, 'customer')) != row.customer_id or read(sub, 'status') != 'active'
            or len(items) != 1 or read(items[0], 'quantity', 1) != 1 or not ident(items[0])
            or ident(read(items[0], 'price')) != row.price_id):
        conflict('Subscription details changed. Refresh your plan before continuing.')
    if read(sub, 'cancel_at_period_end') or read(sub, 'cancel_at'):
        conflict('Resume automatic renewal before changing plans.')
    if read(sub, 'schedule') or read(sub, 'pending_update'):
        conflict('Resolve the pending plan change first.')
    if read(sub, 'collection_method') != 'charge_automatically' or read(sub, 'pause_collection'):
        conflict('Automatic collection is required to change this subscription.')
    item = items[0]
    end = read(item, 'current_period_end') or read(sub, 'current_period_end')
    if not end or end != ts(row.current_period_end) or end <= time.time()+60:
        conflict('The current paid billing period could not be verified.')
    current = read(item, 'price')
    recurring = read(current, 'recurring')
    if (read(current, 'currency') != offer['currency'] or
            read(recurring, 'interval') != offer['interval'] or
            read(recurring, 'interval_count', 1) != offer['interval_count']):
        conflict('Changing currency or billing frequency requires assistance.')
    for status in ('open', 'draft'):
        invoices = stripe.v1.invoices.list({'subscription':row.subscription_id, 'status':status, 'limit':1})
        if read(invoices, 'data', []):
            conflict('Resolve the outstanding invoice before changing plans.')
    return item, end


def update_details(quote):
    return {'items':[{'id':quote['item'], 'price':quote['target'], 'quantity':1}],
            'proration_date':quote['at'], 'proration_behavior':'always_invoice'}


def preview_amounts(stripe, quote):
    invoice = stripe.v1.invoices.create_preview({
        'customer':quote['customer'], 'subscription':quote['subscription'],
        'subscription_details':update_details(quote)})
    lines = read(invoice, 'lines')
    amount = read(invoice, 'amount_due')
    if (read(invoice, 'livemode') is not quote['live'] or
            ident(read(invoice, 'customer')) != quote['customer'] or
            read(invoice, 'currency') != quote['currency'] or
            type(amount) is not int or amount < 0 or read(lines, 'has_more')):
        conflict('Stripe could not verify the amount due. Please refresh.')
    credit = charge = 0
    saw_target = False
    for line in read(lines, 'data', []) or []:
        details = read(read(line, 'parent'), 'subscription_item_details')
        price = ident(read(read(read(line, 'pricing'), 'price_details'), 'price')) or ident(read(line, 'price'))
        if (read(details, 'proration', read(line, 'proration')) is not True or
                price not in (quote['current'], quote['target'])):
            conflict('Additional invoice items require a billing review.')
        if price == quote['target']:
            charge += read(line,'amount')
            saw_target = True
        else:
            credit += read(line,'amount')
    if not saw_target or charge < 0 or credit > 0:
        conflict('Stripe could not verify the prorated charges.')
    return {'due_minor':amount, 'charge_minor':charge, 'credit_minor':credit,
            'adjustment_minor':amount-charge-credit}


def prepare(stripe, row, sub, offer, live, db, body):
    """The caller holds the user's row lock across validation and dispatch."""
    saved = db.get(ReactChallenge, quote_key(row), populate_existing=True)
    confirming = body.get('confirm') is True
    if confirming:
        supplied = body.get('quote_id')
        if (not saved or saved.purpose != QUOTE or saved.user_id != row.user_id
                or saved.expires_at <= datetime.utcnow() or not isinstance(supplied, str)
                or not secrets.compare_digest(saved.binding_hash, hashlib.sha256(supplied.encode()).hexdigest())):
            conflict('Your quote expired or changed. Review the price again.')
        prior = json.loads(saved.challenge)
    item, end = validate_subscription(stripe, row, sub, offer, live)
    downgrade = lower_tier('core', row.plan, offer['key'])
    quote = {'live':live, 'customer':row.customer_id, 'subscription':row.subscription_id,
             'item':ident(item), 'current':row.price_id, 'target':offer['stripe_price_id'],
             'latest':ident(read(sub, 'latest_invoice')), 'plan':offer['key'],
             'currency':offer['currency'], 'renewal_minor':offer['price_minor'],
             'renewal_at':end, 'interval':offer['interval'], 'interval_count':offer['interval_count'],
             'downgrade':downgrade, 'at':prior['at'] if confirming else int(time.time())}
    if confirming and any(prior.get(k) != v for k,v in quote.items()):
        conflict('Subscription details changed. Review the new price.')
    if downgrade:
        quote['due_minor'] = 0
    else:
        quote.update(preview_amounts(stripe, quote))
    if not confirming:
        nonce = secrets.token_hex(32)
        if saved is None:
            saved = ReactChallenge(id=quote_key(row), purpose=QUOTE, user_id=row.user_id)
            db.add(saved)
        if saved.purpose != QUOTE or saved.user_id != row.user_id:
            conflict('Could not reserve a plan change.')
        saved.binding_hash = hashlib.sha256(nonce.encode()).hexdigest()
        saved.challenge = json.dumps(quote, sort_keys=True)
        saved.expires_at = datetime.fromtimestamp(min(end-60,quote['at']+TTL),timezone.utc).replace(tzinfo=None)
        result = {k:v for k,v in quote.items() if k not in ('customer','subscription','item','current','target','live','latest','at')}
        result.update(quote_id=nonce, expires_at=ts(saved.expires_at))
        db.commit()
        return {'preview':result}
    if prior != quote or saved.expires_at <= datetime.utcnow():
        conflict('The amount or billing period changed. Review the new price.')
    if downgrade:
        return schedule_downgrade(stripe,sub,offer,'core',row.current_period_end,
                                  body.get('confirm_downgrade'), operation=saved.binding_hash)
    # A retry cannot use the same key with changed parameters, even across workers.
    updated = stripe.v1.subscriptions.update(row.subscription_id,
        {**update_details(quote), 'payment_behavior':'pending_if_incomplete',
         'expand':['latest_invoice']}, {'idempotency_key':'pruvs-core-upgrade-'+saved.binding_hash})
    if (ident(updated) != row.subscription_id or read(updated,'livemode') is not live or
            ident(read(updated,'customer')) != row.customer_id):
        conflict('Refresh billing to verify this plan change.')
    # Webhooks alone grant the new plan. A hosted invoice can handle SCA or a declined card.
    result = {'activation':'after_verified_payment'}
    invoice = read(updated,'latest_invoice')
    if (read(invoice,'status') == 'open' and ident(invoice) != quote['latest']
            and ident(read(invoice,'customer')) == row.customer_id
            and read(invoice,'currency') == quote['currency'] and read(invoice,'amount_due') == quote['due_minor']):
        url = read(invoice,'hosted_invoice_url') or ''
        if url.startswith('https://invoice.stripe.com/'):
            result['url'] = url
    return result
