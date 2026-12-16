"""Atomic, merchant-reviewed loyalty receipt packages.

Customer-consented receipts are reviewed together once the complete package
is collected. Receipt QR codes are not required for package review. A package approval credits the complete remaining set together;
it never asserts that bank or POS settlement was independently verified.
"""
from datetime import timedelta
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import case, func, select, tuple_, or_
from sqlalchemy.orm import Session

from .db import get_db
from .models import Merchant, Membership, Program, ReceiptClaim, Reward, Store, Staff, utcnow
from .models_v06 import ReceiptEvidenceAccess
from .models_v12 import CustomerClaimCode
from .pilot_readiness_v069 import require_reward_schema
from .pilot_v05 import aware
from .pilot_v06 import approval_guard, _evidence_response
from .receipt_claim_access_v0610 import code_is_unlocked
from .security import merchant_actor

router = APIRouter(tags=['Loyalty receipt packages'])


class PackageApproval(BaseModel):
    program_id: str = Field(min_length=36, max_length=36)
    consumer_id: str = Field(min_length=20, max_length=100)
    claim_ids: list[str] = Field(min_length=1, max_length=30)


def _manager(staff):
    if staff.role not in ('owner', 'manager'):
        raise HTTPException(403, 'Merchant manager role required')


def _reviewed(review,staff,code,now):
    # The inbox is advisory. Approval still rechecks the staff-specific evidence.
    recent=bool(review and aware(now)-timedelta(minutes=15)<=aware(review.at)<=aware(now))
    if recent and review.action=='package_view':return True
    return bool(recent and code and code_is_unlocked(code,staff.id,now=now)
                and aware(review.at)>=aware(code.unlocked_at))


@router.get('/v1/merchant/claims/history')
def completed_claim_history(offset:int=Query(0,ge=0),q:str=Query('',max_length=120),
                            status:str=Query('all',pattern=r'^(all|approved|rejected)$'),
                            staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Read-only receipt decision history; never expose receipt images or access codes."""
    _manager(staff)
    c=ReceiptClaim
    scope=[c.merchant_id==staff.merchant_id,
           c.status.in_(('approved','rejected')) if status=='all' else c.status==status]
    source=(select(c,Program.title,Program.currency,Store.name)
            .outerjoin(Program,(Program.id==c.program_id)&(Program.merchant_id==c.merchant_id))
            .outerjoin(Store,(Store.id==Program.store_id)&(Store.merchant_id==c.merchant_id)))
    search=q.strip().lower()
    if search:
        scope.append(or_(func.lower(Program.title).contains(search,autoescape=True),
                         func.lower(Store.name).contains(search,autoescape=True),
                         func.lower(c.consumer_id).contains(search,autoescape=True),
                         func.lower(c.external_receipt_id).contains(search,autoescape=True)))
    source=source.where(*scope)
    count=db.scalar(select(func.count()).select_from(source.subquery()))
    size=30
    rows=db.execute(source.order_by(c.created_at.desc(),c.id.desc()).offset(offset).limit(size))
    result=[{'claim_id':claim.id,'program_title':title,'currency':currency,
             'location_name':location,'consumer_label':claim.consumer_id[:10],
             'receipt_reference':claim.external_receipt_id,'amount_minor':claim.amount_minor,
             'status':claim.status,'submitted_at':claim.created_at.isoformat()}
            for claim,title,currency,location in rows]
    return {'rows':result,'count':count,'next_offset':offset+size if offset+size<count else None}

@router.get('/v1/merchant/claims/packages')
def receipt_packages(staff: Staff = Depends(merchant_actor), db: Session = Depends(get_db)):
    return _receipt_packages(staff,db)

@router.get('/v1/merchant/claims/packages/page')
def receipt_packages_page(offset:int=Query(0,ge=0),q:str=Query('',max_length=120),
                          staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    return _receipt_packages(staff,db,offset=offset,search=q,paged=True)

def _receipt_packages(staff,db,*,offset=0,search='',paged=False):
    _manager(staff)
    from sqlalchemy import inspect
    if not inspect(db.get_bind()).has_table(CustomerClaimCode.__tablename__):
        if paged:raise HTTPException(503,'Receipt package storage is temporarily unavailable.')
        return []
    # Prioritize complete groups before imposing the inbox bound. Limiting raw
    # claims can split a package or starve every newer complete purchase.
    c=ReceiptClaim
    scope=(c.merchant_id==staff.merchant_id,c.status=='pending',c.source_system=='pruvs')
    count=func.count(c.id)
    ready=case(((Membership.id.is_not(None)) &
                (count==Program.stamps_required-Membership.stamps),0),else_=1)
    grouped=(
        select(c.program_id,c.consumer_id,count.label('size'))
        .select_from(c)
        .join(Program,(Program.id==c.program_id)&(Program.merchant_id==c.merchant_id))
        .outerjoin(Membership,(Membership.program_id==c.program_id)&(Membership.consumer_id==c.consumer_id))
        .where(*scope)
        .group_by(c.program_id,c.consumer_id,Membership.id,Membership.stamps,Program.stamps_required)
    )
    search=search.strip().lower()
    if search:
        from sqlalchemy import or_
        grouped=grouped.join(Store,(Store.id==Program.store_id)&(Store.merchant_id==c.merchant_id))
        match=or_(func.lower(Program.title).contains(search,autoescape=True),
                  func.lower(Store.name).contains(search,autoescape=True),
                  func.lower(c.consumer_id).contains(search,autoescape=True),
                  func.lower(c.external_receipt_id).contains(search,autoescape=True))
        # HAVING selects whole groups, not matching individual receipts.
        grouped=grouped.having(func.max(case((match,1),else_=0))==1)
    total=db.scalar(select(func.count()).select_from(grouped.subquery())) if paged else None
    page_size=5
    ordered=grouped.order_by(ready,func.min(c.created_at),c.program_id,c.consumer_id)
    queue=db.execute(ordered.offset(offset).limit(page_size) if paged else ordered.limit(200))
    keys=[]
    oversized={}
    remaining=200
    for program_id,consumer_id,size in queue:
        if paged and size>30:
            oversized[(program_id,consumer_id)]=size
            continue
        if size>200:continue
        if size>remaining:break
        keys.append((program_id,consumer_id))
        remaining-=size
    if not keys and not oversized:return {'rows':[],'count':total,'next_offset':None} if paged else []
    selected=tuple_(c.program_id,c.consumer_id).in_(keys)
    access=ReceiptEvidenceAccess
    rank=func.row_number().over(partition_by=access.claim_id,
                                order_by=(access.at.desc(),access.id.desc()))
    reviews=(select(access.claim_id,access.action,access.at,rank.label('position'))
             .join(c,c.id==access.claim_id)
             .where(*scope,selected,access.merchant_id==staff.merchant_id,
                    access.staff_id==staff.id,access.action.in_(('view','package_view'))).subquery())
    code=CustomerClaimCode
    query=(select(c,Program,Membership,code,reviews.c.action,reviews.c.at)
           .select_from(c)
           .join(Program,(Program.id==c.program_id)&(Program.merchant_id==c.merchant_id))
           .outerjoin(Membership,(Membership.program_id==c.program_id)&(Membership.consumer_id==c.consumer_id))
           .outerjoin(code,(code.claim_id==c.id)&(code.merchant_id==c.merchant_id))
           .outerjoin(reviews,(reviews.c.claim_id==c.id)&(reviews.c.position==1))
           .where(*scope,selected).order_by(c.created_at,c.id))
    now=utcnow()
    groups=defaultdict(list)
    reviewed={}
    context={}
    for record in db.execute(query):
        claim,program,member,unlock,action,at=record
        key=(claim.program_id,claim.consumer_id)
        groups[key].append(claim)
        context[key]=(program,member)
        reviewed[claim.id]=_reviewed(record if at else None,staff,unlock,now)
    result=[]
    for program_id,consumer_id in keys:
        key=(program_id,consumer_id)
        if key not in groups:continue
        rows=groups[key]
        program,member=context[key]
        needed=max(0,program.stamps_required-(member.stamps if member else 0))
        items = [
            {'claim_id': c.id, 'amount_minor': c.amount_minor,
             'submitted_at': c.created_at.isoformat(),
             'reviewed': reviewed[c.id]}
            for c in rows
        ]
        complete = bool(member and needed > 0 and len(items) == needed and
                        all(item['reviewed'] for item in items))
        result.append({
            'program_id': program_id, 'program_title': program.title, 'currency':program.currency,
            'consumer_id': consumer_id,
            'consumer_label': consumer_id[:10],
            'required': program.stamps_required,
            'already_verified': member.stamps if member else 0,
            'remaining': needed,
            'pending_count': len(items), 'items': items,
            'ready_to_approve': complete,
            'ready_for_review': bool(member and needed>0 and len(items)==needed),
            'reviewed_count': sum(item['reviewed'] for item in items),
            'message': ('Ready for one atomic package approval' if complete else
                        'Review every receipt in the complete package before approving the voucher'),
        })
    if paged:
        for (program_id,consumer_id),size in oversized.items():
            program=db.get(Program,program_id)
            result.append({'program_id':program_id,'program_title':program.title,'currency':program.currency,
                'consumer_id':consumer_id,'consumer_label':consumer_id[:10],
                'pending_count':size,'remaining':program.stamps_required,'items':[],
                'ready_for_review':False,'ready_to_approve':False,'blocked':True})
        return {'rows':result,'count':total,
                'next_offset':offset+page_size if offset+page_size<total else None}
    return result


def _locked_package(payload,staff,db):
    _manager(staff)
    require_reward_schema(db)
    program = db.get(Program, payload.program_id)
    if not program or program.merchant_id != staff.merchant_id:
        raise HTTPException(404, 'Loyalty program not found')
    if program.status not in ('published', 'paused'):
        raise HTTPException(409, 'This loyalty program is not eligible for review')
    merchant = db.get(Merchant, staff.merchant_id)
    store = db.get(Store, program.store_id)
    if not merchant or merchant.status != 'active' or not store or not store.active or store.merchant_id!=staff.merchant_id:
        raise HTTPException(409, 'Merchant or store is unavailable')
    membership = db.scalar(
        select(Membership).where(
            Membership.program_id == program.id,
            Membership.consumer_id == payload.consumer_id
        ).with_for_update()
    )
    if not membership:
        raise HTTPException(409, 'Customer has left this program; receipt package cannot be approved')
    needed = program.stamps_required - membership.stamps
    if needed < 1 or needed > 30:
        raise HTTPException(409, 'Loyalty package criteria cannot be completed')
    ids = payload.claim_ids
    if len(ids) != needed or len(set(ids)) != len(ids):
        raise HTTPException(409, f'Exactly {needed} distinct pending receipts are required')
    pending = db.scalars(
        select(ReceiptClaim)
        .where(ReceiptClaim.merchant_id == staff.merchant_id,
               ReceiptClaim.program_id == program.id,
               ReceiptClaim.consumer_id == payload.consumer_id,
               ReceiptClaim.status == 'pending')
        .with_for_update()
    ).all()
    # Reject stale selections and overfilled packages instead of silently
    # awarding some receipts and leaving other submitted receipts behind.
    if {c.id for c in pending} != set(ids):
        raise HTTPException(409, 'Receipt package has changed; refresh before approving')
    if any(claim.source_system!='pruvs' for claim in pending):
        raise HTTPException(409,'Only customer-consented receipt packages can be processed here')
    return program,membership,pending


@router.post('/v1/merchant/claims/packages/approve')
def approve_receipt_package(payload: PackageApproval,
                            staff: Staff = Depends(merchant_actor),
                            db: Session = Depends(get_db)):
    program,membership,pending=_locked_package(payload,staff,db)
    for claim in pending:
        if claim.amount_minor < program.min_purchase_minor:
            raise HTTPException(409, 'Receipt does not meet minimum purchase criteria')
        # Every consented image needs a recent review by this staff member.
        # Failure rolls back ALL decisions; receipt QR codes are not required.
        approval_guard(db, claim, staff, package_review=True)
    for claim in pending:
        claim.status = 'approved'
    membership.stamps += len(pending)
    awarded = False
    if membership.stamps >= program.stamps_required:
        membership.stamps -= program.stamps_required
        db.add(Reward(
            merchant_id=staff.merchant_id, program_id=program.id,
            consumer_id=payload.consumer_id, source_claim_id=pending[-1].id
        ))
        awarded = True
    db.commit()
    return {'status': 'approved', 'approved_receipts': len(pending),
            'reward_awarded': awarded, 'stamps': membership.stamps,
            'message': 'Merchant confirmed the complete receipt package; not independent payment confirmation'}


@router.post('/v1/merchant/claims/packages/{claim_id}/evidence')
def review_package_receipt(claim_id:str,payload:PackageApproval,
                           staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    _manager(staff)
    program=db.get(Program,payload.program_id)
    if not program or program.merchant_id!=staff.merchant_id:
        raise HTTPException(404,'Loyalty program not found')
    merchant=db.get(Merchant,staff.merchant_id)
    store=db.get(Store,program.store_id)
    if (program.status not in ('published','paused') or not merchant or merchant.status!='active'
            or not store or not store.active or store.merchant_id!=staff.merchant_id):
        raise HTTPException(409,'This receipt package is unavailable for review')
    member=db.scalar(select(Membership).where(Membership.program_id==program.id,
                                             Membership.consumer_id==payload.consumer_id))
    if not member:raise HTTPException(409,'Customer has left this program')
    pending=db.scalars(select(ReceiptClaim).where(
        ReceiptClaim.merchant_id==staff.merchant_id,ReceiptClaim.program_id==program.id,
        ReceiptClaim.consumer_id==payload.consumer_id,ReceiptClaim.status=='pending')).all()
    ids={c.id for c in pending}
    needed=program.stamps_required-member.stamps
    if (needed<1 or len(pending)!=needed or len(payload.claim_ids)!=needed
            or set(payload.claim_ids)!=ids or claim_id not in ids):
        raise HTTPException(409,'The complete receipt package is required. Refresh before reviewing.')
    claim=next(c for c in pending if c.id==claim_id)
    return _evidence_response(claim,staff,db,action='package_view')


class PackageRejection(PackageApproval):
    reason:str=Field(min_length=3,max_length=300)

    @field_validator('reason',mode='before')
    @classmethod
    def trim_reason(cls,value):
        return value.strip() if isinstance(value,str) else value

@router.post('/v1/merchant/claims/packages/reject')
def reject_receipt_package(payload:PackageRejection,staff:Staff=Depends(merchant_actor),
                           db:Session=Depends(get_db)):
    from .models_v06 import ReceiptEvidence
    program,membership,pending=_locked_package(payload,staff,db)
    for claim in pending:approval_guard(db,claim,staff,package_review=True)
    for claim in pending:
        claim.status='rejected'
        db.get(ReceiptEvidence,claim.id).rejection_reason=payload.reason.strip()
    db.commit()
    return {'status':'rejected','rejected_receipts':len(pending),'reward_awarded':False}
