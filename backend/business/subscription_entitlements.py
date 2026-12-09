"""Staging subscription entitlements; preserve records and legacy pilot access."""
import os
from contextlib import contextmanager
from datetime import timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, func, inspect
from .models import DELETED_PROGRAM_STATUS, Merchant, Store, Staff, Program, utcnow
from .billing_models import BusinessBillingAccount as Account, BusinessBillingPlan as Plan, BusinessAIUsage as Usage


def extension_ready(db):
    inspector=inspect(db.connection())
    return all(inspector.has_table(t) for t in ('merchant_billing_plan_details','merchant_billing_ai_usage'))


def paid_plan(db,mid):
    if os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower()!='true':
        return None
    if not inspect(db.connection()).has_table(Account.__tablename__):
        return None
    account=db.get(Account,mid)
    if not account or not account.subscription_id:
        return None  # preserve unpaid pilot merchants
    end=account.paid_through
    if end and end.tzinfo is None:
        end=end.replace(tzinfo=timezone.utc)
    if not end or end<=utcnow() or account.status in ('unpaid','incomplete','incomplete_expired'):
        raise HTTPException(403,'A paid subscription is required to add resources or generate AI content.')
    # A payment-confirmed current Stripe price is the source of truth if a
    # webhook left the denormalized plan key stale.
    plan_key=account.plan
    if account.price_id:
        matched=db.scalar(select(Plan.key).where(Plan.stripe_price_id==account.price_id))
        if matched:
            plan_key=matched
    plan=db.get(Plan,plan_key)
    if not plan:
        raise HTTPException(503,'Subscription limits are unavailable.')
    return plan


def usage_counts(db,mid):
    return {'locations':int(db.scalar(select(func.count()).select_from(Store).where(Store.merchant_id==mid,Store.active.is_(True))) or 0),
            'staff':int(db.scalar(select(func.count()).select_from(Staff).where(Staff.merchant_id==mid,Staff.active.is_(True),Staff.role!='platform_admin')) or 0),
            'programs':int(db.scalar(select(func.count()).select_from(Program).where(
                Program.merchant_id==mid, Program.status.not_in(('archived', DELETED_PROGRAM_STATUS)),
            )) or 0)}


def month_key():
    return utcnow().astimezone(timezone.utc).strftime('%Y-%m')


def ai_used(db,mid):
    if not extension_ready(db):
        return None
    return int(db.scalar(select(func.coalesce(func.sum(Usage.credits),0)).where(Usage.merchant_id==mid,Usage.month_key==month_key())) or 0)


def lock_merchant(db,mid):
    db.scalar(select(Merchant).where(Merchant.id==mid).with_for_update())


def require_capacity(db,mid,resource):
    lock_merchant(db,mid)
    plan=paid_plan(db,mid)
    if plan:
        used=usage_counts(db,mid)[resource]
        limit=getattr(plan,resource)
        if used>=limit:
            message='Subscription limit reached. Upgrade your plan or free up capacity.'
            if resource=='locations':
                raise HTTPException(409, detail={'code':'SUBSCRIPTION_LOCATION_LIMIT','message':message,
                    'used':used,'limit':limit,'resource':resource})
            raise HTTPException(409,message)


@contextmanager
def ai_generation(db,mid,kind):
    lock_merchant(db,mid)
    plan=paid_plan(db,mid)
    if not plan:
        yield
        return
    if not extension_ready(db):
        raise HTTPException(503,'AI credit metering is not ready.')
    cost={'text':1,'artwork':3}[kind]
    month=month_key()
    if ai_used(db,mid)+cost>plan.ai_credits:
        raise HTTPException(429,'Monthly AI credit limit reached.')
    try:
        yield
        db.add(Usage(id=str(uuid4()),merchant_id=mid,month_key=month,kind=kind,credits=cost))
        db.commit()
    except Exception:
        db.rollback()
        raise
