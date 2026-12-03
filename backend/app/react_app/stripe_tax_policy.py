"""Shared tax decision gate for the Stripe subscription catalogs.

No tax assumptions, registrations, or live tax collection are made by this module.
A platform operator must explicitly configure the policy and confirmed tax code.
"""
import os
from fastapi import HTTPException


def value(obj,key,default=None):
    if obj is None:
        return default
    return obj.get(key,default) if hasattr(obj,'get') else getattr(obj,key,default)


def catalog_tax_policy(stripe):
    policy=os.getenv('STRIPE_TAX_POLICY','').strip().lower()
    if policy == 'not_registered':
        # The operator has explicitly confirmed non-registration; keep advertised totals fixed.
        return {'tax_behavior':'inclusive','automatic_tax':False,'tax_code':None}
    if policy != 'registered':
        raise HTTPException(409,'Confirm the company VAT status before publishing a subscription price.')
    code=os.getenv('STRIPE_TAX_CODE','').strip()
    if not code.startswith('txcd_'):
        raise HTTPException(409,'A confirmed Stripe product tax code is required.')
    try:
        settings=stripe.v1.tax.settings.retrieve()
        registrations=stripe.v1.tax.registrations.list({'status':'active','limit':100})
        active=any(value(r,'country')=='RO' and value(r,'status')=='active'
                   for r in value(registrations,'data',[]))
    except Exception:
        raise HTTPException(503,'Stripe Tax registration could not be verified.')
    if value(settings,'status')!='active' or not active:
        raise HTTPException(409,'Configure the Stripe head office and active Romanian tax registration first.')
    return {'tax_behavior':'inclusive','automatic_tax':True,'tax_code':code}
