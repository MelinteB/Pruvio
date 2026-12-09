"""Tenant-scoped location lifecycle, dependency summaries and management audit."""
from sqlalchemy import String, DateTime, Text, ForeignKey, inspect, select, func
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import HTTPException
from .db import Base
from .models import Merchant, Store, Program, Membership, ReceiptClaim, Reward, Promotion, PurchaseCode, uid, utcnow
from datetime import datetime
import json

class ArchivedLocation(Base):
    __tablename__ = 'merchant_location_archives_v0624'
    store_id: Mapped[str] = mapped_column(ForeignKey('stores.id'), primary_key=True)
    merchant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class ManagementAudit(Base):
    __tablename__ = 'merchant_management_audit_v0624'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    merchant_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False)
    object_type: Mapped[str] = mapped_column(String(20), nullable=False)
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[str] = mapped_column(Text, default='{}', nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

def management_ready(db):
    i=inspect(db.connection())
    return i.has_table(ArchivedLocation.__tablename__) and i.has_table(ManagementAudit.__tablename__)

def require_management(db):
    if not management_ready(db):
        raise HTTPException(503,'Location management migration is not ready.')

def lock_merchant(db, merchant_id):
    db.scalar(select(Merchant).where(Merchant.id==merchant_id).with_for_update())

def require_single_published_program_per_location(db, program):
    """Allow one live loyalty offer per location; merchant lock serializes changes."""
    active_id=db.scalar(select(Program.id).where(
        Program.merchant_id==program.merchant_id,
        Program.store_id==program.store_id,
        Program.status=='published',
        Program.id!=program.id,
    ).limit(1))
    if active_id:
        raise HTTPException(409,detail={
            'code':'ACTIVE_PROGRAM_EXISTS',
            'message':'Only one active loyalty program is allowed per location. Pause the current program before publishing or resuming another.',
            'location_id':program.store_id,
            'active_program_id':active_id,
            'blockers':[{'type':'program','view':'loyalty','program_id':active_id,
                         'store_id':program.store_id,'action':'pause','count':1}],
        })

def archived(db, store):
    if not management_ready(db):return False
    row=db.get(ArchivedLocation,store.id)
    return bool(row and row.merchant_id==store.merchant_id)

def audit(db, staff, kind, object_id, action, details=None):
    if not management_ready(db):return
    db.add(ManagementAudit(merchant_id=staff.merchant_id,actor_id=staff.id,
                           object_type=kind,object_id=object_id,action=action,
                           details=json.dumps(details or {},ensure_ascii=False)))

def program_counts(db, p):
    count=lambda model, *where: db.scalar(select(func.count(model.id)).where(model.program_id==p.id,*where)) or 0
    outstanding=count(Reward,Reward.merchant_id==p.merchant_id,Reward.status.in_(('available','reserved')))
    purchase_codes=count(PurchaseCode,PurchaseCode.merchant_id==p.merchant_id)
    redemptions=0
    try:
        from .models_v067 import DiscountRedemption
        if inspect(db.get_bind()).has_table(DiscountRedemption.__tablename__):
            redemptions=count(DiscountRedemption,DiscountRedemption.merchant_id==p.merchant_id)
    except Exception:
        redemptions=0
    return {'memberships':count(Membership),
            'in_progress_memberships':count(Membership,Membership.stamps>0),
            'pending_claims':count(ReceiptClaim,ReceiptClaim.merchant_id==p.merchant_id,ReceiptClaim.status=='pending'),
            'outstanding_rewards':outstanding,
            'outstanding_reward_minor':outstanding*p.reward_minor,
            'purchase_codes':purchase_codes,
            'redemptions':redemptions,
            'campaigns':count(Promotion,Promotion.merchant_id==p.merchant_id)}

def location_counts(db, store):
    programs=db.scalars(select(Program).where(Program.store_id==store.id,Program.merchant_id==store.merchant_id)).all()
    counts={'programs':len(programs),'published_programs':sum(p.status=='published' for p in programs),
            'pending_claims':0,'outstanding_rewards':0,'in_progress_memberships':0,
            'purchase_codes':0,'redemptions':0,'campaigns':0}
    for p in programs:
        summary=program_counts(db,p)
        for k in ('pending_claims','outstanding_rewards','in_progress_memberships','purchase_codes','redemptions','campaigns'):counts[k]+=summary[k]
    return counts

def program_lifecycle_blockers(db, program):
    """Return the next UI destinations for a blocked program transition."""
    summary=program_counts(db,program)
    steps=[]
    if program.status=='published':
        steps.append({'type':'program','view':'loyalty','program_id':program.id,
                      'title':program.title,'status':program.status,'action':'pause','count':1})
    if summary['pending_claims']:
        steps.append({'type':'claims','view':'claims','program_id':program.id,
                      'title':'Review pending receipt claims','count':summary['pending_claims']})
    if summary['outstanding_rewards']:
        steps.append({'type':'rewards','view':'integrations','program_id':program.id,
                      'title':'Resolve outstanding rewards','count':summary['outstanding_rewards']})
    if summary['in_progress_memberships']:
        steps.append({'type':'member_progress','view':'loyalty','program_id':program.id,
                      'title':'Review customer progress','count':summary['in_progress_memberships']})
    return steps

def location_retirement_blockers(db, store, *, deleting=False):
    """Return actionable, tenant-safe steps that prevent archive/delete."""
    programs=db.scalars(select(Program).where(
        Program.store_id==store.id,Program.merchant_id==store.merchant_id
    ).order_by(Program.title)).all()
    steps=[]
    if deleting and not archived(db,store):
        steps.append({'type':'archive_location','view':'stores','location_id':store.id,
                      'title':'Archive this location first','count':1})
    if deleting:
        for p in programs:
            summary=program_counts(db,p)
            steps.append({'type':'program','view':'loyalty','program_id':p.id,
                          'title':p.title,'status':p.status,
                          'campaigns':summary['campaigns'],
                          'memberships':summary['memberships'],
                          'pending_claims':summary['pending_claims'],
                          'outstanding_rewards':summary['outstanding_rewards'],
                          'purchase_codes':summary['purchase_codes'],
                          'redemptions':summary['redemptions'],
                          'count':1})
            for campaign in db.scalars(select(Promotion).where(
                Promotion.program_id==p.id,Promotion.merchant_id==store.merchant_id
            ).order_by(Promotion.created_at.desc())).all():
                steps.append({'type':'campaign','view':'promotions','campaign_id':campaign.id,
                              'program_id':p.id,'title':campaign.headline,
                              'status':campaign.status,'count':1})
        return steps
    for p in programs:
        summary=program_counts(db,p)
        if p.status=='published':
            steps.append({'type':'program','view':'loyalty','program_id':p.id,
                          'title':p.title,'status':p.status,'action':'pause',
                          'count':1})
        if summary['pending_claims']:
            steps.append({'type':'claims','view':'claims','program_id':p.id,
                          'title':p.title,'count':summary['pending_claims']})
        if summary['outstanding_rewards']:
            steps.append({'type':'rewards','view':'integrations','program_id':p.id,
                          'title':p.title,'count':summary['outstanding_rewards']})
        if summary['in_progress_memberships']:
            steps.append({'type':'member_progress','view':'loyalty','program_id':p.id,
                          'title':p.title,'count':summary['in_progress_memberships']})
    return steps

def require_retirable(db,store):
    c=location_counts(db,store)
    if c['published_programs'] or c['pending_claims'] or c['outstanding_rewards'] or c['in_progress_memberships']:
        raise HTTPException(409,detail={'code':'LOCATION_HAS_ACTIVE_DEPENDENCIES',
            'message':'This location still has active loyalty or customer records.',
            'blockers':location_retirement_blockers(db,store)})

def prevent_duplicate_location(db,staff,payload,exclude=None):
    rows=db.scalars(select(Store).where(Store.merchant_id==staff.merchant_id)).all()
    normalized=lambda s:' '.join((s or '').casefold().split())
    for s in rows:
        if s.id!=exclude and normalized(s.name)==normalized(payload.name) and (
            normalized(s.address)==normalized(payload.address) or
            (abs(s.latitude-payload.latitude)<0.00001 and abs(s.longitude-payload.longitude)<0.00001)):
            raise HTTPException(409,'A matching location already exists. Edit or restore that location.')
