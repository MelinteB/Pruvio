"""Read-only cash and customer-credit matching for recorded Stripe sandbox invoices.

Not a bank payout reconciliation or fiscal document. Unsupported allocations,
credit notes and currency mismatches require manual review.
"""
def read(obj,key,default=None):
    if obj is None:return default
    return obj.get(key,default) if hasattr(obj,'get') else getattr(obj,key,default)

def ident(obj):
    return obj if isinstance(obj,str) else read(obj,'id')

def records(obj):
    return read(obj,'data',[]) or []

def match_invoice(stripe,invoice,expected_currency):
    if (read(invoice,'livemode') is not False or read(invoice,'status')!='paid'
        or read(invoice,'paid_out_of_band') is True or read(invoice,'currency')!=expected_currency
        or read(invoice,'amount_remaining')!=0):
        raise ValueError('Invoice state or currency mismatch')
    if read(invoice,'pre_payment_credit_notes_amount',0) or read(invoice,'post_payment_credit_notes_amount',0):
        raise ValueError('Credit notes require separate reconciliation')
    total,paid,start,end=(read(invoice,k) for k in ('total','amount_paid','starting_balance','ending_balance'))
    if any(type(x) is not int for x in (total,paid,start,end)) or paid<0:
        raise ValueError('Incomplete invoice totals')
    delta=end-start
    if total!=paid+delta or read(invoice,'amount_due')!=paid:
        raise ValueError('Invoice allocation requires review')
    if delta>0 and not (start<0 and end<=0):
        raise ValueError('Unsupported customer balance allocation')
    if delta<0 and not (paid==0 and total<0 and end<=0):
        raise ValueError('Unsupported balance credit')
    result={'invoice_id':ident(invoice),'currency':expected_currency,'invoice_total_minor':total,
        'cash_paid_minor':paid,'customer_credit_applied_minor':max(delta,0),
        'customer_credit_issued_minor':max(-delta,0),'balance_transaction_ids':[],
        'stripe_fee_minor':None,'stripe_net_minor':None,'settlement_currency':None,
        'bank_reconciled':False,'fiscal_issued':False}
    if paid==0:
        status='credit_applied' if delta>0 else 'credit_issued' if delta<0 else 'zero_due'
        return {**result,'status':status,'stripe_fee_minor':0,'stripe_net_minor':0}
    payments=stripe.v1.invoice_payments.list({'invoice':ident(invoice),'status':'paid','limit':100})
    if read(payments,'has_more'):raise ValueError('Payment pagination required')
    ids=set();currencies=set();fee=net=allocated=0
    for item in records(payments):
        payment=read(item,'payment')
        pi=ident(read(payment,'payment_intent'))
        amount=read(item,'amount_paid')
        if read(payment,'type')!='payment_intent' or not pi or type(amount) is not int or amount<=0:
            raise ValueError('Non-Stripe charge payment')
        intent=stripe.v1.payment_intents.retrieve(pi)
        charge_id=ident(read(intent,'latest_charge'))
        if not charge_id:raise ValueError('Missing charge')
        charge=stripe.v1.charges.retrieve(charge_id)
        if read(charge,'refunded') or int(read(charge,'amount_refunded',0))>0 or read(charge,'disputed'):
            return {**result,'status':'risk_review'}
        if (ident(read(charge,'customer'))!=ident(read(invoice,'customer'))
            or read(charge,'livemode') is not False or read(charge,'currency')!=expected_currency
            or read(charge,'amount_captured')!=amount or read(charge,'paid') is not True):
            raise ValueError('Charge ownership or allocation mismatch')
        tid=ident(read(charge,'balance_transaction'))
        if not tid or tid in ids:raise ValueError('Missing or duplicate balance transaction')
        txn=stripe.v1.balance_transactions.retrieve(tid)
        if ident(txn)!=tid or ident(read(txn,'source'))!=charge_id:
            raise ValueError('Balance transaction source mismatch')
        ids.add(tid);currencies.add(read(txn,'currency'))
        fee+=int(read(txn,'fee'));net+=int(read(txn,'net'));allocated+=amount
    if not ids or len(currencies)!=1 or None in currencies or allocated!=paid:
        raise ValueError('Payment totals incomplete')
    return {**result,'status':'stripe_matched','balance_transaction_ids':sorted(ids),
            'settlement_currency':currencies.pop(),'stripe_fee_minor':fee,'stripe_net_minor':net}
