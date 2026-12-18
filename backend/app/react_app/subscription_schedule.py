"""Stripe-managed end-of-paid-period downgrades for both staging applications."""
from datetime import datetime, timezone
from fastapi import HTTPException
import os
import hashlib
import logging
from calendar import monthrange
import time
from uuid import uuid4

log=logging.getLogger('pruvs.billing.schedule')


def next_phase_end(timestamp,interval,count):
    start=datetime.fromtimestamp(timestamp,timezone.utc)
    if interval not in ('month','year') or not isinstance(count,int) or not 1<=count<=36:
        raise ValueError('Unsupported recurring interval')
    total=start.year*12+start.month-1+count*(12 if interval=='year' else 1)
    year,month=divmod(total,12)
    month+=1
    return int(start.replace(year=year,month=month,day=min(start.day,monthrange(year,month)[1])).timestamp())


RANKS={'core':{'free':0,'plus':1,'business':2},'business':{'starter':0,'growth':1,'enterprise':2}}

def read(obj,key,default=None):
    if obj is None:return default
    return obj.get(key,default) if hasattr(obj,'get') else getattr(obj,key,default)

def ident(obj):
    return obj if isinstance(obj,str) else read(obj,'id')

def metadata_dict(obj):
    """Stripe SDK >=15 resources are no longer dictionaries (even empty metadata)."""
    if obj is None:
        return {}
    if isinstance(obj,dict):
        return obj.copy()
    convert=getattr(obj,'to_dict',None)
    if callable(convert):
        result=convert()
        if isinstance(result,dict):
            return result
    raise TypeError('Unsupported Stripe metadata object')


def expected_live(application):
    return application == 'core' and os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', '').lower() == 'true' and os.getenv('PRUVS_STRIPE_MODE', '').lower() == 'live'


def lower_tier(application,current,target):
    return RANKS[application][target]<RANKS[application][current]

def pending_downgrade(stripe,sub,application):
    sid=ident(read(sub,'schedule'))
    if not sid:return None
    schedule=stripe.v1.subscription_schedules.retrieve(sid)
    meta=read(schedule,'metadata',{})
    if (read(schedule,'livemode') is not expected_live(application) or read(schedule,'status')!='active' or ident(read(schedule,'subscription'))!=ident(sub)
        or ident(read(schedule,'customer'))!=ident(read(sub,'customer'))
        or read(meta,'pruvs_downgrade_app')!=application):
        return None
    target=read(meta,'pruvs_target_plan')
    effective=int(read(meta,'pruvs_effective_at',0))
    if target not in RANKS[application] or effective<=int(time.time()):return None
    target_price=read(meta,'pruvs_target_price')
    if not any(read(p,'start_date')==effective and len(read(p,'items',[]) or [])==1 and ident(read(read(p,'items')[0],'price'))==target_price for p in (read(schedule,'phases',[]) or [])):
        return None
    return {'plan':target,'effective_at':datetime.fromtimestamp(effective,timezone.utc).isoformat(),
            'price_id':target_price}

def schedule_downgrade(stripe,sub,offer,application,paid_until,confirmed,*,operation=None):
    if confirmed is not True:
        raise HTTPException(422,'Confirm the downgrade and its effective date.')
    items=read(read(sub,'items'),'data',[]) or []
    if (read(sub,'livemode') is not expected_live(application) or read(sub,'status')!='active' or len(items)!=1
        or read(items[0],'quantity',1)!=1 or read(sub,'schedule') or read(sub,'pending_update')
        or read(sub,'cancel_at_period_end') or read(sub,'cancel_at')):
        raise HTTPException(409,'Resolve the existing subscription change or cancellation first.')
    item=items[0]
    start=read(item,'current_period_start') or read(sub,'current_period_start')
    end=read(item,'current_period_end') or read(sub,'current_period_end')
    if not paid_until or not start or not end:
        raise HTTPException(409,'The current paid billing period could not be verified.')
    if paid_until.tzinfo is None:paid_until=paid_until.replace(tzinfo=timezone.utc)
    if int(paid_until.timestamp())!=int(end) or int(end)<=int(time.time())+60:
        raise HTTPException(409,'The current paid billing period could not be verified.')
    # This first implementation supports ordinary prepaid, single-item SaaS
    # subscriptions only. Never erase unusual tax/discount/collection settings.
    if (read(sub,'collection_method')!='charge_automatically' or read(sub,'discounts')
        or read(sub,'default_tax_rates') or read(sub,'pause_collection') or read(sub,'pending_invoice_item_interval')
        or read(item,'discounts') or read(item,'tax_rates') or read(item,'billing_thresholds')
        or read(read(sub,'automatic_tax'),'enabled') or read(sub,'transfer_data')
        or read(sub,'on_behalf_of') or read(sub,'application_fee_percent')):
        raise HTTPException(409,'This subscription requires assisted downgrade scheduling.')
    current=read(item,'price')
    if read(current,'currency')!=offer['currency']:
        raise HTTPException(409,'Changing billing currency requires assisted scheduling.')
    next_end=next_phase_end(end,offer['interval'],offer['interval_count'])
    subscription_id=ident(sub)
    token=hashlib.sha256((subscription_id+str(end)+offer['stripe_price_id']+(operation or uuid4().hex)).encode()).hexdigest()
    api=stripe.v1.subscription_schedules
    options={'idempotency_key':'pruvs-downgrade-create-'+token}
    try:
        schedule=api.create({'from_subscription':subscription_id},options)
    except Exception:
        # A lost response must replay the same create, never create a second schedule.
        schedule=api.create({'from_subscription':subscription_id},options)
    schedule_id=ident(schedule)
    if (not schedule_id or read(schedule,'livemode') is not expected_live(application)
        or ident(read(schedule,'subscription'))!=subscription_id or read(schedule,'status')!='active'
        or ident(read(schedule,'customer'))!=ident(read(sub,'customer'))):
        raise ValueError('Unexpected schedule ownership or state')
    try:
        current_phase=read(schedule,'current_phase')
        phases=read(schedule,'phases',[]) or []
        phase_start=read(current_phase,'start_date')
        if len(phases)!=1 or not phase_start or phase_start>=end:
            raise ValueError('Unexpected existing schedule phases')
        phase=phases[0]
        phase_items=read(phase,'items',[]) or []
        if len(phase_items)!=1 or ident(read(phase_items[0],'price'))!=ident(current):
            raise ValueError('Schedule current price mismatch')
        # Preserve the copied phase's ordinary billing overrides. Other customized
        # settings require manual review, not destructive replacement.
        if any(read(phase,k) for k in ('discounts','default_tax_rates','add_invoice_items','trial_end','pause_collection','billing_thresholds','transfer_data','on_behalf_of','application_fee_percent')) or read(phase_items[0],'discounts') or read(phase_items[0],'tax_rates'):
            raise ValueError('Unsupported phase customization')
        common={'proration_behavior':'none','automatic_tax':{'enabled':False}}
        for field in ('collection_method','description'):
            if read(phase,field):common[field]=read(phase,field)
        if ident(read(phase,'default_payment_method')):
            common['default_payment_method']=ident(read(phase,'default_payment_method'))
        invoice_settings=read(phase,'invoice_settings')
        if invoice_settings:
            settings={}
            issuer=read(invoice_settings,'issuer')
            if issuer:
                if read(issuer,'type')!='self':raise ValueError('Unsupported invoice issuer')
                settings['issuer']={'type':'self'}
            if read(invoice_settings,'days_until_due') is not None:settings['days_until_due']=read(invoice_settings,'days_until_due')
            if read(invoice_settings,'account_tax_ids'):settings['account_tax_ids']=[ident(x) for x in read(invoice_settings,'account_tax_ids')]
            if settings:common['invoice_settings']=settings
        old_item={'price':ident(current),'quantity':1}
        item_metadata=metadata_dict(read(phase_items[0],'metadata'))
        if item_metadata:old_item['metadata']=item_metadata
        old={**common,'start_date':phase_start,'end_date':end,'items':[old_item]}
        if read(phase,'billing_cycle_anchor'):old['billing_cycle_anchor']=read(phase,'billing_cycle_anchor')
        phase_metadata=metadata_dict(read(phase,'metadata'))
        if phase_metadata:old['metadata']=phase_metadata
        new={**common,'start_date':end,'end_date':next_end,
             'items':[{'price':offer['stripe_price_id'],'quantity':1}],
             'metadata':{'pruvs_app':application,'pruvs_plan':offer['key']}}
        # Same-cadence changes occur exactly on the existing renewal boundary.
        # Do not request a redundant anchor reset in flexible billing mode.
        recurring=read(current,'recurring',{})
        if read(recurring,'interval')!=offer['interval'] or read(recurring,'interval_count',1)!=offer['interval_count']:
            new['billing_cycle_anchor']='phase_start'
        metadata={'pruvs_downgrade_app':application,'pruvs_target_plan':offer['key'],
                  'pruvs_target_price':offer['stripe_price_id'],'pruvs_effective_at':str(end)}
        updated=api.update(schedule_id,{'end_behavior':'release','proration_behavior':'none',
            'phases':[old,new],'metadata':metadata},{'idempotency_key':'pruvs-downgrade-update-'+token})
    except Exception as exc:
        import traceback
        # Record the exact failing source line, not customer data or request bodies.
        frames=traceback.extract_tb(exc.__traceback__)
        location=next((str(frame.lineno) for frame in reversed(frames) if frame.filename.endswith('subscription_schedule.py')),'unknown')
        log.warning('Stripe downgrade schedule update failed: line=%s type=%s code=%s param=%s request_id=%s',location,type(exc).__name__,getattr(exc,'code',None),getattr(exc,'param',None),getattr(exc,'request_id',None))
        # A network error may mean Stripe accepted the update. Inspect it before
        # releasing anything; never release an uncertain or changed schedule.
        try:
            actual=api.retrieve(schedule_id)
            if read(read(actual,'metadata',{}),'pruvs_target_price')==offer['stripe_price_id']:
                updated=actual
            else:
                if len(read(actual,'phases',[]) or [])==1 and read(actual,'status')=='active':
                    api.release(schedule_id,{})
                raise ValueError('Schedule update failed')
        except Exception as recovery_error:
            log.warning('Stripe downgrade recovery: type=%s code=%s param=%s',type(recovery_error).__name__,getattr(recovery_error,'code',None),getattr(recovery_error,'param',None))
            raise HTTPException(502,'Downgrade scheduling could not be verified. Refresh billing before retrying.')
    result=pending_downgrade(stripe,{'id':subscription_id,'customer':read(sub,'customer'),'schedule':ident(updated)},application)
    if not result:raise HTTPException(502,'Downgrade scheduling could not be verified. Refresh billing before retrying.')
    return {'scheduled':True,**result}

def cancel_downgrade(stripe,sub,application):
    pending=pending_downgrade(stripe,sub,application)
    if not pending or read(sub,'status')!='active' or datetime.fromisoformat(pending['effective_at']).timestamp()<=time.time()+60:
        raise HTTPException(409,'No future Pruvs downgrade to cancel.')
    schedule_id=ident(read(sub,'schedule'))
    stripe.v1.subscription_schedules.release(schedule_id,{})
    return {'cancelled':True}
