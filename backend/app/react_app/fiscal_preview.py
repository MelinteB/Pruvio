"""Fiscal invoice preparation for Stripe-paid subscriptions.

Sandbox output is a non-fiscal preview. No ANAF submission, fiscal numbering or
provider issuance is performed. The fiscal issuer must be separately authorized.
"""
from datetime import datetime, timezone
from fastapi import HTTPException


def value(obj,key,default=None):
    if obj is None:
        return default
    return obj.get(key,default) if hasattr(obj,'get') else getattr(obj,key,default)


def fiscal_preview(invoice, application):
    if application not in ('core','business') or value(invoice,'livemode') is not False:
        raise HTTPException(422,'Only sandbox Stripe invoices may be previewed.')
    if value(invoice,'status')!='paid':
        raise HTTPException(409,'The Stripe invoice has not been paid.')
    invoice_id=value(invoice,'id')
    if not invoice_id:
        raise HTTPException(422,'Missing Stripe invoice reference.')
    if value(value(invoice,'lines'),'has_more'):
        raise HTTPException(409,'Invoice has additional lines; manual review required.')
    address=value(invoice,'customer_address') or {}
    tax_ids=[{'type':value(t,'type'),'value':value(t,'value')} for t in (value(invoice,'customer_tax_ids',[]) or [])]
    lines=[{'description':value(line,'description'),'quantity':value(line,'quantity'),
            'amount_minor':value(line,'amount')} for line in (value(value(invoice,'lines'),'data',[]) or [])]
    blockers=['Fiscal issuer legal identity, VAT policy, invoice series and authorized fiscal provider must be configured.']
    if not value(invoice,'customer_name') or not value(address,'country'):
        blockers.append('Customer billing name or address is incomplete.')
    if application=='business' and not tax_ids:
        blockers.append('Merchant fiscal identification must be verified before fiscal issuance.')
    return {'document_type':'non_fiscal_sandbox_preview','application':application,'stripe_invoice_id':invoice_id,
            'stripe_invoice_number':value(invoice,'number'),'status':'provider_not_configured',
            'currency':value(invoice,'currency'),'subtotal_minor':value(invoice,'subtotal'),
            'total_minor':value(invoice,'total'),'amount_paid_minor':value(invoice,'amount_paid'),
            'customer':{'name':value(invoice,'customer_name'),'email':value(invoice,'customer_email'),
                        'country':value(address,'country'),'city':value(address,'city'),
                        'postal_code':value(address,'postal_code'),'line1':value(address,'line1'),'tax_ids':tax_ids},
            'lines':lines,'fiscal_number':None,'anaf_status':'not_submitted',
            'blockers':blockers}
