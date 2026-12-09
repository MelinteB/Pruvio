"""Fiscal invoice preparation for Stripe-paid subscriptions.

Sandbox output is a non-fiscal preview. No ANAF submission, fiscal numbering or
provider issuance is performed. The fiscal issuer must be separately authorized.
"""
from datetime import datetime, timezone
import os
import hashlib
import json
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
    result={'document_type':'non_fiscal_sandbox_preview','application':application,'stripe_invoice_id':invoice_id,
            'stripe_invoice_number':value(invoice,'number'),'status':'provider_not_configured',
            'currency':value(invoice,'currency'),'subtotal_minor':value(invoice,'subtotal'),
            'total_minor':value(invoice,'total'),'amount_paid_minor':value(invoice,'amount_paid'),
            'customer':{'name':value(invoice,'customer_name'),'email':value(invoice,'customer_email'),
                        'country':value(address,'country'),'city':value(address,'city'),
                        'postal_code':value(address,'postal_code'),'line1':value(address,'line1'),'tax_ids':tax_ids},
            'lines':lines,'fiscal_number':None,'anaf_status':'not_submitted',
            'blockers':blockers}

    result['preparation']=prepare_document(invoice,result)
    return result


def prepare_document(invoice, preview):
    """Build a reproducible accounting handoff, never issue or submit a document."""
    issuer={key:os.getenv('PRUVS_FISCAL_'+env,'').strip() for key,env in (
        ('name','ISSUER_NAME'),('cif','ISSUER_CIF'),('address','ISSUER_ADDRESS'),
        ('series','SERIES_'+preview['application'].upper()))}
    blockers=[]
    if not all(issuer.values()):
        blockers.append('Issuer identity or invoice series is missing.')
    if os.getenv('STRIPE_TAX_POLICY')!='not_registered':
        blockers.append('Confirmed non-VAT tax policy is required for this workflow.')
    customer=preview['customer']
    if not all(customer.get(k) for k in ('name','country','city','line1')):
        blockers.append('Customer billing name or address is incomplete.')
    if customer.get('country')!='RO' or preview['currency']!='ron':
        blockers.append('Cross-border or non-RON invoices require accountant review.')
    if preview['application']=='business' and not customer['tax_ids']:
        blockers.append('Merchant fiscal identification must be verified before fiscal issuance.')
    if value(invoice,'paid_out_of_band') is True or value(invoice,'amount_remaining')!=0:
        blockers.append('Payment settlement requires review.')
    total,subtotal,paid=(preview[k] for k in ('total_minor','subtotal_minor','amount_paid_minor'))
    taxes=value(invoice,'total_taxes',[]) or []
    lines=preview['lines']
    if (any(type(x) is not int for x in (total,subtotal,paid)) or not lines
            or any(type(x['amount_minor']) is not int for x in lines)):
        blockers.append('Invoice totals or lines are incomplete.')
    else:
        if sum(x['amount_minor'] for x in lines)!=total or subtotal!=total or any(value(t,'amount',0)!=0 for t in taxes):
            blockers.append('Invoice tax, discounts or line totals require accountant review.')
        if total<=0 or any(x['amount_minor']<0 for x in lines):
            blockers.append('Proration or credit adjustment requires accountant review before issuance.')
    if value(invoice,'pre_payment_credit_notes_amount',0) or value(invoice,'post_payment_credit_notes_amount',0):
        blockers.append('Credit notes require separate accountant review.')
    paid_at=value(value(invoice,'status_transitions'),'paid_at')
    document={'schema_version':1,'kind':'non_fiscal_sandbox_accounting_draft',
              'application':preview['application'],'source_invoice_id':preview['stripe_invoice_id'],
              'issuer':issuer,'customer':customer,'currency':preview['currency'],
              'invoice_total_minor':total,'cash_paid_minor':paid,'lines':lines,
              'stripe_starting_balance_minor':value(invoice,'starting_balance'),
              'stripe_ending_balance_minor':value(invoice,'ending_balance'),
              'payment_date':datetime.fromtimestamp(paid_at,timezone.utc).isoformat() if type(paid_at) is int else None,
              'vat_policy':os.getenv('STRIPE_TAX_POLICY','unconfigured'),
              'fiscal_number':None,'anaf_status':'not_submitted'}
    document['reference']=hashlib.sha256((preview['application']+':'+preview['stripe_invoice_id']).encode()).hexdigest()
    document['snapshot_sha256']=hashlib.sha256(json.dumps(document,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {'status':'review_required' if blockers else 'ready_for_provider_review',
            'blockers':blockers,'provider':'not_connected','document':document}
