"""Reconcile an existing payment without creating any Stripe resources."""
from datetime import timezone
from urllib.parse import urlsplit


def obj(item):
    return item if isinstance(item,dict) else item.to_dict()


def ident(value):
    return value if isinstance(value,str) else (value or {}).get('id')


def destination(url, host):
    parsed=urlsplit(url or '')
    if parsed.scheme!='https' or parsed.netloc!=host or not parsed.path.startswith('/'):
        raise ValueError('Invalid hosted payment destination')
    return url


def find_attempt(api, attempt):
    if attempt.session_id:
        session=obj(api.retrieve(attempt.session_id))
        if session.get('id')!=attempt.session_id:
            raise ValueError('Unexpected Checkout session')
        return session
    start=int(attempt.created_at.replace(tzinfo=timezone.utc).timestamp())
    pages=api.list({'created':{'gte':start-300,'lte':start+86400},'limit':100})
    for i, item in enumerate(pages.auto_paging_iter()):
        if i>=300:
            break
        session=obj(item)
        if (session.get('metadata') or {}).get('pruvs_attempt')==attempt.attempt_key:
            return session
    return None


def recover(api, uid, live, account, attempt, bind, invoice_subscription, reconcile):
    """Caller holds the user lock. No browser-provided payment identifiers."""
    review={'state':'review'}
    pending={'state':'pending'}
    customer=account.customer_id if account else None
    sid=account.subscription_id if account else None
    if not sid or account.status in ('none','canceled','incomplete_expired'):
        if not attempt:
            return {'state':'none'}
        if attempt.mode!=('live' if live else 'test'):
            return review
        session=find_attempt(api.checkout.sessions,attempt)
        if not session:
            return review
        meta=session.get('metadata') or {}
        if (session.get('livemode') is not live or session.get('mode')!='subscription'
                or session.get('client_reference_id')!=str(uid)
                or meta.get('pruvs_attempt')!=attempt.attempt_key or meta.get('pruvs_app')!='core'
                or (customer and ident(session.get('customer'))!=customer)):
            return review
        if session.get('status')=='expired':
            return {'state':'expired'}
        bound=bind(session)
        if bound.user_id!=uid or bound.plan!=meta.get('pruvs_plan'):
            return review
        if session.get('status')=='open':
            return {'state':'open','url':destination(session.get('url'),'checkout.stripe.com')}
        if session.get('status')!='complete':
            return review
        sid=ident(session.get('subscription'))
        customer=ident(session.get('customer'))
    if not sid or not customer:
        return pending
    sub=obj(api.subscriptions.retrieve(sid))
    if (sub.get('id')!=sid or sub.get('livemode') is not live
            or ident(sub.get('customer'))!=customer):
        return review
    if sub.get('status') in ('canceled','incomplete_expired'):
        return {'state':'expired'} if not account or account.status=='canceled' else review
    iid=ident(sub.get('latest_invoice'))
    if not iid:
        return pending
    invoice=obj(api.invoices.retrieve(iid, {'expand':['payments.data.payment.payment_intent']}))
    if (invoice.get('id')!=iid or invoice.get('livemode') is not live
            or ident(invoice.get('customer'))!=customer or invoice_subscription(invoice)!=sid):
        return review
    # A missing balance or a currency shared by two unrelated objects is
    # insufficient evidence to offer a Core payment action.
    balance = invoice.get('amount_remaining')
    if type(balance) is not int or balance < 0 or invoice.get('currency') not in ('ron','eur'):
        return review
    if invoice.get('status')=='open' and balance>0:
        if invoice.get('paid_out_of_band') or invoice.get('paid') is True:
            return review
        url=invoice.get('hosted_invoice_url')
        if not url or invoice.get('attempted') is not True:
            return pending
        payments = invoice.get('payments') or {}
        if payments.get('has_more') or not payments.get('data'):
            return pending
        actions = []
        for entry in payments['data']:
            if entry.get('status') == 'canceled':
                continue
            if entry.get('status') != 'open':
                return pending
            intent = (entry.get('payment') or {}).get('payment_intent')
            if not isinstance(intent, dict):
                return pending
            if (intent.get('livemode') is not live or ident(intent.get('customer')) != customer
                    or intent.get('currency') != invoice.get('currency')):
                return review
            if 'amount' in intent and (type(intent['amount']) is not int or intent['amount'] != balance):
                return review
            status = intent.get('status')
            if status not in ('requires_action', 'requires_payment_method'):
                return pending
            actions.append('authenticate' if status == 'requires_action' else 'invoice')
        if len(actions) != 1:
            return pending
        result = {'state':actions[0], 'url':destination(url,'invoice.stripe.com')}
        if invoice.get('billing_reason') == 'subscription_cycle':
            # Display details only from the same authenticated, actionable invoice.
            renewal = {}
            if invoice.get('currency') == 'ron' and type(invoice['amount_remaining']) is int:
                renewal['ron_minor'] = invoice['amount_remaining']
            retry = invoice.get('next_payment_attempt')
            if type(retry) is int and retry > 0 and invoice.get('collection_method') == 'charge_automatically':
                renewal['retry_at'] = retry
            result['renewal'] = renewal
        return result
    if (invoice.get('status')!='paid' or invoice.get('paid_out_of_band')
            or invoice.get('amount_remaining')!=0 or sub.get('pending_update')
            or sub.get('status')!='active'):
        return pending
    if reconcile(sub,invoice)!=uid:
        return review
    return {'state':'verified'}

