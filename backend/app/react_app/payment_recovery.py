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
    invoice=obj(api.invoices.retrieve(iid))
    if (invoice.get('id')!=iid or invoice.get('livemode') is not live
            or ident(invoice.get('customer'))!=customer or invoice_subscription(invoice)!=sid):
        return review
    if invoice.get('status')=='open' and invoice.get('amount_remaining',0)>0:
        url=invoice.get('hosted_invoice_url')
        if not url or invoice.get('attempted') is not True:
            return pending
        return {'state':'invoice','url':destination(url,'invoice.stripe.com')}
    if (invoice.get('status')!='paid' or invoice.get('paid_out_of_band')
            or invoice.get('amount_remaining')!=0 or sub.get('pending_update')
            or sub.get('status')!='active'):
        return pending
    if reconcile(sub,invoice)!=uid:
        return review
    return {'state':'verified'}
