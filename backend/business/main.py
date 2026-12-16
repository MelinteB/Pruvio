from datetime import datetime, timezone, timedelta
from math import asin, cos, radians, sin, sqrt
import secrets
import hashlib
import re
import csv
from io import StringIO
from fastapi import Request
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, func, inspect
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, Field
from fastapi.responses import Response
from .db import get_db, engine
from .config import get_settings
from .merchant_enrollment import router as merchant_enrollment_router
from .merchant_reviews import router as merchant_reviews_router
from .password_recovery import router as password_recovery_router
from .staff_management import router as staff_management_router
from .models import DELETED_PROGRAM_STATUS, Merchant, Staff, Store, Program, Membership, ReceiptClaim, Reward, Campaign, PurchaseCode, Promotion, utcnow
from .models_v067 import DiscountRedemption
from .google_places_v0618 import router as google_places_router, linked_place_id, validate_store_place
from .models_v0618 import MerchantStorePlace
from .security import merchant_actor, customer_actor, verify_password, encode_merchant_token, decode
from .login_security import authenticate_merchant, authenticate_platform_admin
from .admin_identity import is_internal_admin_email
from . import management_v0624 as management
from .campaign_availability import campaign_availability, campaign_accepts_new_activity
from .schemas import LoginIn, StoreIn, StoreUpdate, ProgramIn, CampaignGoal, CampaignIn, ReceiptProofIn, ConfirmIn, DemoReceiptIn

settings=get_settings()
app=FastAPI(title='Pruvs Business API',version='0.6.48',docs_url='/docs' if settings.app_env!='production' else None)
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=False,
                   allow_methods=['GET','POST','PUT','PATCH','DELETE'],allow_headers=['Authorization','Content-Type'])
app.include_router(merchant_enrollment_router)
app.include_router(merchant_reviews_router)
app.include_router(password_recovery_router)
app.include_router(staff_management_router)
app.include_router(google_places_router)
from .ai_campaign_v067 import router as ai_campaign_router
app.include_router(ai_campaign_router)
from .ai_campaign_artwork_v0611 import router as ai_artwork_router
app.include_router(ai_artwork_router)
from .media_v067 import router as media_router
app.include_router(media_router)
from .pilot_readiness_v069 import router as receipt_readiness_router
app.include_router(receipt_readiness_router)
from .pilot_enrollment_v0612 import router as pilot_enrollment_router
app.include_router(pilot_enrollment_router)
from .customer_pilot_eligibility_v0614 import router as customer_eligibility_router
app.include_router(customer_eligibility_router)
from .receipt_packages_v0618 import router as receipt_package_router
app.include_router(receipt_package_router)
from .campaign_ai_profiles_v0727 import router as campaign_ai_profiles_router
app.include_router(campaign_ai_profiles_router)
from .billing import router as billing_router
app.include_router(billing_router)

def owned(db, cls, object_id, merchant_id):
    item=db.get(cls,object_id)
    if item is None or item.merchant_id!=merchant_id or (cls is Program and item.status==DELETED_PROGRAM_STATUS):
        raise HTTPException(404,'Not found')
    return item

def merchant_check(staff):
    if staff.role not in ('owner','manager'):
        raise HTTPException(403,'Merchant manager role required')

def store_json(s, db=None):
    return dict(id=s.id,merchant_id=s.merchant_id,name=s.name,address=s.address,
                latitude=s.latitude,longitude=s.longitude,active=s.active,
                google_place_id=linked_place_id(db,s.id) if db is not None else None)

def program_json(p):
    return dict(id=p.id,store_id=p.store_id,merchant_id=p.merchant_id,title=p.title,
                description=p.description,stamps_required=p.stamps_required,
                min_purchase_minor=p.min_purchase_minor,reward_minor=p.reward_minor,
                currency=p.currency,status=p.status)

def campaign_json(c):
    return dict(id=c.id,title=c.title,goal=c.goal,message=c.message,status=c.status,generator=c.generator)

def dist_km(a,b,c,d):
    R=6371.0088
    lat1,lat2=radians(a),radians(c)
    h=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin(radians(d-b)/2)**2
    return 2*R*asin(min(1,sqrt(h)))

def aware(dt):
    if dt is None:return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

@app.get('/health')
def health():
    return {'service':'Pruvs Business','version':'0.6.47','status':'ok'}

@app.get('/ready', include_in_schema=False)
def readiness():
    # Read only: do not run migrations implicitly in the request path.
    from .schema_readiness import check_schema
    try:
        checks=check_schema(engine())
        if not all(checks.values()):
            return JSONResponse(status_code=503,content={'status':'unavailable','version':'0.6.47'})
        return {'status':'ready','version':'0.6.47'}
    except Exception:
        return JSONResponse(status_code=503,content={'status':'unavailable','version':'0.6.47'})

@app.get('/v1/merchant/login-options', include_in_schema=False)
def merchant_login_options(response: Response):
    from .login_options import login_options
    response.headers['Cache-Control'] = 'no-store'
    return login_options()


@app.post('/v1/merchant/login')
def login(payload:LoginIn, request:Request, db:Session=Depends(get_db)):
    return authenticate_merchant(payload, request, db)

@app.post('/v1/platform/admin/login')
def platform_admin_login(payload:LoginIn, request:Request, db:Session=Depends(get_db)):
    return authenticate_platform_admin(payload, request, db)

@app.get('/v1/platform/admin/me')
def platform_admin_me(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    from .pilot_enrollment_v0612 import require_platform_admin
    require_platform_admin(staff)
    m=db.get(Merchant,staff.merchant_id)
    return {'merchant_id':m.id,'merchant_name':m.name,'role':staff.role,
            'email':None if is_internal_admin_email(staff.email) else staff.email}

@app.get('/v1/merchant/me')
def me(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    m=db.get(Merchant,staff.merchant_id)
    return {'merchant_id':m.id,'merchant_name':m.name,'email':staff.email,'role':staff.role,'staff_id':staff.id}

@app.get('/v1/merchant/overview')
def overview(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    m=staff.merchant_id
    counts=lambda cls:db.scalar(select(func.count(cls.id)).where(cls.merchant_id==m))
    pending=db.scalar(select(func.count(ReceiptClaim.id)).where(ReceiptClaim.merchant_id==m,ReceiptClaim.status=='pending'))
    redeemed=db.scalar(select(func.count(Reward.id)).where(Reward.merchant_id==m,Reward.status=='redeemed'))
    return {'stores':counts(Store),'programs':counts(Program),'campaigns':counts(Campaign),
            'pending_claims':pending,'redeemed_rewards':redeemed}

@app.get('/v1/merchant/stores')
def get_stores(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    return [{**store_json(s,db=db),'archived':management.archived(db,s),**management.location_counts(db,s)} for s in db.scalars(select(Store).where(Store.merchant_id==staff.merchant_id)).all()]

@app.post('/v1/merchant/stores',status_code=201)
def add_store(payload:StoreIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    management.lock_merchant(db,staff.merchant_id)
    from .subscription_entitlements import require_capacity
    if getattr(payload,'active',True): require_capacity(db,staff.merchant_id,'locations')
    management.prevent_duplicate_location(db,staff,payload)
    place = validate_store_place(db, payload.google_place_id) if payload.google_place_id else None
    s = Store(merchant_id=staff.merchant_id, **payload.model_dump(exclude={'google_place_id'}))
    db.add(s)
    if place:
        db.flush()
        db.add(MerchantStorePlace(store_id=s.id, merchant_id=staff.merchant_id, place_id=place['place_id']))
    db.flush()
    management.audit(db,staff,'location',s.id,'create')
    db.commit()
    db.refresh(s)
    return store_json(s,db=db)

@app.put('/v1/merchant/stores/{store_id}')
def update_store(store_id:str,payload:StoreUpdate,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    store=db.scalar(select(Store).where(Store.id==store_id,Store.merchant_id==staff.merchant_id))
    if not store:raise HTTPException(404,'Location not found')
    management.lock_merchant(db,staff.merchant_id)
    db.refresh(store)
    if management.archived(db,store) and payload.active:
        raise HTTPException(409,'Restore the archived location first.')
    if not payload.active:management.require_retirable(db,store)
    management.prevent_duplicate_location(db,staff,payload,exclude=store.id)
    before=store.active
    if payload.active and not before:
        from .subscription_entitlements import require_capacity
        require_capacity(db,staff.merchant_id,'locations')
    for key,value in payload.model_dump().items():setattr(store,key,value)
    management.audit(db,staff,'location',store.id,'update',{'active_before':before,'active_after':store.active})
    db.commit();db.refresh(store)
    return store_json(store,db=db)

@app.post('/v1/merchant/stores/{store_id}/archive')
def archive_location(store_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff);management.require_management(db);management.lock_merchant(db,staff.merchant_id)
    store=owned(db,Store,store_id,staff.merchant_id)
    management.require_retirable(db,store)
    if not management.archived(db,store):
        store.active=False
        db.add(management.ArchivedLocation(store_id=store.id,merchant_id=staff.merchant_id))
        management.audit(db,staff,'location',store.id,'archive')
        db.commit()
    return {**store_json(store,db=db),'archived':True}

@app.post('/v1/merchant/stores/{store_id}/restore')
def restore_location(store_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff);management.require_management(db);management.lock_merchant(db,staff.merchant_id)
    store=owned(db,Store,store_id,staff.merchant_id)
    row=db.get(management.ArchivedLocation,store.id)
    if row and row.merchant_id==staff.merchant_id:
        db.delete(row);management.audit(db,staff,'location',store.id,'restore');db.commit()
    # Restored to inactive; activation is an explicit separate action.
    return {**store_json(store,db=db),'archived':False}

@app.delete('/v1/merchant/stores/{store_id}')
def delete_location(store_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff);management.require_management(db);management.lock_merchant(db,staff.merchant_id)
    store=owned(db,Store,store_id,staff.merchant_id)
    if not management.archived(db,store):
        raise HTTPException(409,detail={'code':'LOCATION_MUST_BE_ARCHIVED',
            'message':'Archive this location before deleting it.',
            'blockers':management.location_retirement_blockers(db,store,deleting=True)})
    if db.scalar(select(Program.id).where(Program.store_id==store.id,Program.merchant_id==staff.merchant_id).limit(1)):
        raise HTTPException(409,detail={'code':'LOCATION_HAS_PROGRAMS',
            'message':'This location still has loyalty programs. Review each program and its campaign history.',
            'blockers':management.location_retirement_blockers(db,store,deleting=True)})
    place=db.get(MerchantStorePlace,store.id)
    archive=db.get(management.ArchivedLocation,store.id)
    management.audit(db,staff,'location',store.id,'delete')
    if place:db.delete(place)
    if archive:db.delete(archive)
    db.delete(store);db.commit()
    return {'deleted':True,'store_id':store_id}

@app.get('/v1/merchant/programs')
def get_programs(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    programs = db.scalars(select(Program).where(
        Program.merchant_id == staff.merchant_id,
        Program.status != DELETED_PROGRAM_STATUS,
    ))
    return [{**program_json(p), **management.program_counts(db, p)} for p in programs]

@app.post('/v1/merchant/programs',status_code=201)
def add_program(payload:ProgramIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    management.lock_merchant(db,staff.merchant_id)
    store=owned(db,Store,payload.store_id,staff.merchant_id)
    if not store.active:raise HTTPException(409,detail={'code':'PROGRAM_LOCATION_INACTIVE',
        'message':'Activate the program location before creating a program.',
        'blockers':[{'type':'location','view':'stores','location_id':store.id,'store_id':store.id,'title':store.name,'status':'inactive','count':1}]})
    from .subscription_entitlements import require_capacity
    require_capacity(db,staff.merchant_id,'programs')
    p=Program(merchant_id=staff.merchant_id,**payload.model_dump())
    db.add(p);db.flush();management.audit(db,staff,'program',p.id,'create');db.commit();db.refresh(p)
    return program_json(p)

@app.post('/v1/merchant/programs/{program_id}/publish')
def publish_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    management.lock_merchant(db,staff.merchant_id)
    p=owned(db,Program,program_id,staff.merchant_id)
    store=owned(db,Store,p.store_id,staff.merchant_id)
    if not store.active:raise HTTPException(409,detail={'code':'PROGRAM_LOCATION_INACTIVE',
        'message':'Activate the program location before publishing.',
        'blockers':[{'type':'location','view':'stores','location_id':store.id,'store_id':store.id,'title':store.name,'status':'inactive','count':1}]})
    if p.status not in ('draft','published'):raise HTTPException(409,'Use resume for paused programs.')
    management.require_single_published_program_per_location(db,p)
    p.status='published';management.audit(db,staff,'program',p.id,'publish');db.commit()
    return program_json(p)


class ProgramEdit(BaseModel):
    store_id: str | None = Field(default=None,min_length=1,max_length=36)
    title: str | None = Field(default=None,min_length=3,max_length=180)
    description: str | None = Field(default=None,max_length=500)
    stamps_required: int | None = Field(default=None,ge=2,le=30)
    min_purchase_minor: int | None = Field(default=None,ge=0,le=10_000_000)
    reward_minor: int | None = Field(default=None,ge=1,le=10_000_000)

@app.patch('/v1/merchant/programs/{program_id}')
def edit_program(program_id:str,payload:ProgramEdit,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    management.lock_merchant(db,staff.merchant_id)
    program=owned(db,Program,program_id,staff.merchant_id)
    changes=payload.model_dump(exclude_unset=True)
    if not changes or any(v is None for v in changes.values()):
        raise HTTPException(422,'Provide at least one valid program change.')
    monetary={'store_id','stamps_required','min_purchase_minor','reward_minor'}
    if program.status!='draft' and monetary.intersection(changes):
        raise HTTPException(409,'Active program criteria cannot change. Pause or create a new program instead.')
    if 'store_id' in changes:
        store=owned(db,Store,changes['store_id'],staff.merchant_id)
        if not store.active:raise HTTPException(409,detail={'code':'PROGRAM_LOCATION_INACTIVE',
            'message':'Activate the program location before changing this program.',
            'blockers':[{'type':'location','view':'stores','location_id':store.id,'store_id':store.id,'title':store.name,'status':'inactive','count':1}]})
    for key,value in changes.items():setattr(program,key,value.strip() if isinstance(value,str) else value)
    management.audit(db,staff,'program',program.id,'edit',{'fields':sorted(changes)})
    db.commit()
    return program_json(program)

@app.post('/v1/merchant/programs/{program_id}/pause')
def pause_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    management.lock_merchant(db,staff.merchant_id)
    merchant_check(staff)
    program=owned(db,Program,program_id,staff.merchant_id)
    if program.status!='published':raise HTTPException(409,'Only published programs may be paused.')
    program.status='paused';management.audit(db,staff,'program',program.id,'pause');db.commit();return program_json(program)

@app.post('/v1/merchant/programs/{program_id}/resume')
def resume_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    management.lock_merchant(db,staff.merchant_id)
    merchant_check(staff)
    program=owned(db,Program,program_id,staff.merchant_id)
    if program.status!='paused':raise HTTPException(409,'Only paused programs may be resumed.')
    store=owned(db,Store,program.store_id,staff.merchant_id)
    if not store.active:raise HTTPException(409,detail={'code':'PROGRAM_LOCATION_INACTIVE',
        'message':'Activate the program location before resuming this program.',
        'blockers':[{'type':'location','view':'stores','location_id':store.id,'store_id':store.id,'title':store.name,'status':'inactive','count':1}]})
    management.require_single_published_program_per_location(db,program)
    program.status='published';management.audit(db,staff,'program',program.id,'resume');db.commit();return program_json(program)

@app.post('/v1/merchant/programs/{program_id}/duplicate',status_code=201)
def duplicate_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    original=owned(db,Program,program_id,staff.merchant_id)
    db.scalar(select(Merchant).where(Merchant.id==staff.merchant_id).with_for_update())
    title=(original.title[:170]+' (copy)')[:180]
    existing=db.scalar(select(Program).where(Program.merchant_id==staff.merchant_id,
        Program.store_id==original.store_id,Program.title==title,Program.status=='draft',
        Program.description==original.description,Program.stamps_required==original.stamps_required,
        Program.min_purchase_minor==original.min_purchase_minor,Program.reward_minor==original.reward_minor).limit(1))
    if existing:return program_json(existing)
    from .subscription_entitlements import require_capacity
    require_capacity(db,staff.merchant_id,'programs')
    copy=Program(merchant_id=staff.merchant_id,store_id=original.store_id,title=title,
        description=original.description,stamps_required=original.stamps_required,
        min_purchase_minor=original.min_purchase_minor,reward_minor=original.reward_minor,
        currency=original.currency,status='draft')
    db.add(copy);db.flush();management.audit(db,staff,'program',copy.id,'duplicate',{'source':original.id});db.commit();db.refresh(copy)
    return program_json(copy)

@app.post('/v1/merchant/programs/{program_id}/archive')
def archive_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    management.lock_merchant(db,staff.merchant_id)
    merchant_check(staff)
    p=db.scalar(select(Program).where(Program.id==program_id,Program.merchant_id==staff.merchant_id).with_for_update())
    if not p or p.status==DELETED_PROGRAM_STATUS:raise HTTPException(404,'Program not found')
    if p.status=='archived':return program_json(p)
    if p.status not in ('draft','paused'):raise HTTPException(409,detail={'code':'PROGRAM_MUST_BE_PAUSED',
        'message':'Pause the program before archiving it.','blockers':management.program_lifecycle_blockers(db,p)})
    blockers=[item for item in management.program_lifecycle_blockers(db,p) if item.get('type')!='program']
    if blockers:
        raise HTTPException(409,detail={'code':'PROGRAM_HAS_ACTIVE_DEPENDENCIES',
            'message':'Resolve customer progress, pending receipts and outstanding rewards before archiving.',
            'blockers':blockers})
    p.status='archived';management.audit(db,staff,'program',p.id,'archive');db.commit();return program_json(p)

@app.post('/v1/merchant/programs/{program_id}/restore')
def restore_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    management.lock_merchant(db,staff.merchant_id)
    merchant_check(staff)
    p=db.scalar(select(Program).where(Program.id==program_id,Program.merchant_id==staff.merchant_id).with_for_update())
    if not p or p.status==DELETED_PROGRAM_STATUS:raise HTTPException(404,'Program not found')
    if p.status!='archived':raise HTTPException(409,'Only archived programs may be restored.')
    # Restoration only returns the program to a private draft. Historical
    # memberships, claims and rewards remain attached and untouched; normal
    # approval and publish checks still apply before it can become live.
    from .subscription_entitlements import require_capacity
    require_capacity(db,staff.merchant_id,'programs')
    p.status='draft';management.audit(db,staff,'program',p.id,'restore');db.commit();return program_json(p)

@app.delete('/v1/merchant/programs/{program_id}')
def delete_program(program_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff);management.require_management(db);management.lock_merchant(db,staff.merchant_id)
    program = db.scalar(select(Program).where(
        Program.id == program_id, Program.merchant_id == staff.merchant_id,
    ).with_for_update())
    if not program:
        raise HTTPException(404, 'Program not found')
    if program.status == DELETED_PROGRAM_STATUS:
        return {'deleted': True, 'program_id': program_id, 'history_retained': True}
    if program.status not in ('draft','archived'):
        raise HTTPException(409,'Pause and archive this program before deleting it.')
    counts=management.program_counts(db,program)
    if any(counts.get(key,0) for key in ('memberships','pending_claims','outstanding_rewards',
                                        'purchase_codes','campaigns','redemptions')):
        total=sum(counts.get(key,0) for key in (
            'memberships','pending_claims','outstanding_rewards','purchase_codes',
            'campaigns','redemptions'))
        raise HTTPException(409,detail={'code':'PROGRAM_HISTORY_RETAINED',
            'message':'This program has customer, purchase-code, campaign, or redemption history. It stays archived so those records remain traceable.',
            'blockers':[{'type':'program_history','view':'loyalty','program_id':program.id,
                         'title':'Retained program history',
                         **{key:counts.get(key,0) for key in (
                             'memberships','pending_claims','outstanding_rewards',
                             'purchase_codes','campaigns','redemptions')},
                         'count':total}]})
    # The workspace counters only include pending claims and unspent rewards.
    # Completed claims and rewards still need the program for historical reads.
    history_retained = (
        db.scalar(select(ReceiptClaim.id).where(ReceiptClaim.program_id == program_id).limit(1)) is not None
        or db.scalar(select(Reward.id).where(Reward.program_id == program_id).limit(1)) is not None
    )
    management.audit(db, staff, 'program', program_id, 'delete')
    if not history_retained:
        from .models_v0726 import ProgramPilotAudit, ProgramPilotEnrollment

        inspector = inspect(db.connection())
        try:
            with db.begin_nested():
                for model in (ProgramPilotAudit, ProgramPilotEnrollment):
                    if inspector.has_table(model.__tablename__):
                        db.query(model).filter(model.program_id == program_id).delete(synchronize_session=False)
                db.delete(program)
                db.flush()
        except IntegrityError as error:
            # A legacy reference can also require the program to stay on file.
            if (getattr(error.orig, 'sqlstate', None) != '23503'
                    and getattr(error.orig, 'sqlite_errorname', None) != 'SQLITE_CONSTRAINT_FOREIGNKEY'):
                raise
            history_retained = True
    if history_retained:
        program.status = DELETED_PROGRAM_STATUS
    db.commit()
    return {'deleted': True, 'program_id': program_id, 'history_retained': history_retained}

@app.get('/v1/merchant/claims')
def get_claims(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    from sqlalchemy import inspect
    from .models_v12 import CustomerClaimCode
    from .receipt_claim_access_v0610 import claim_access_flags
    claims=db.scalars(select(ReceiptClaim).where(
        ReceiptClaim.merchant_id==staff.merchant_id
    ).order_by(ReceiptClaim.created_at.desc()).limit(100)).all()
    pending_ids=[c.id for c in claims if c.status=='pending']
    codes={}
    if pending_ids and inspect(db.get_bind()).has_table(CustomerClaimCode.__tablename__):
        rows=db.scalars(select(CustomerClaimCode).where(
            CustomerClaimCode.merchant_id==staff.merchant_id,
            CustomerClaimCode.claim_id.in_(pending_ids)
        )).all()
        codes={row.claim_id:row for row in rows}
    return [
        {'id':c.id,'program_id':c.program_id,'consumer_id':c.consumer_id,
         'receipt_id':c.external_receipt_id,'amount_minor':c.amount_minor,
         'status':c.status,
         **claim_access_flags(codes.get(c.id),staff.id,pending=c.status=='pending')}
        for c in claims
    ]

@app.post('/v1/merchant/claims/{claim_id}/approve')
def approve_claim(claim_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    c=db.scalar(select(ReceiptClaim).where(ReceiptClaim.id==claim_id,ReceiptClaim.merchant_id==staff.merchant_id).with_for_update())
    if not c:raise HTTPException(404,'Claim not found')
    if c.status!='pending':raise HTTPException(409,'Claim already processed')
    from .pilot_v06 import approval_guard
    # v1.2 customer-QR claims must be approved as one complete package.
    # Keep the legacy single-claim route for older receipt pilots only.
    from .models_v12 import CustomerClaimCode
    from sqlalchemy import inspect
    from .models_v06 import ReceiptEvidence
    if ((c.source_system=='pruvs' and db.get(ReceiptEvidence,c.id)) or
            (inspect(db.get_bind()).has_table(CustomerClaimCode.__tablename__) and db.get(CustomerClaimCode,c.id))):
        raise HTTPException(409,'This receipt belongs to a package. Review all required receipts and approve the package together.')
    approval_guard(db,c,staff)
    p=owned(db,Program,c.program_id,staff.merchant_id)
    membership=db.scalar(select(Membership).where(Membership.consumer_id==c.consumer_id,Membership.program_id==p.id).with_for_update())
    if not membership:raise HTTPException(409,'Membership missing')
    # In a multi-worker production implementation, use SELECT FOR UPDATE and a
    # transaction/advisory lock for this membership before modifying stamps.
    c.status='approved'
    membership.stamps+=1
    awarded=False
    if membership.stamps>=p.stamps_required:
        membership.stamps-=p.stamps_required
        db.add(Reward(merchant_id=staff.merchant_id,program_id=p.id,consumer_id=c.consumer_id,source_claim_id=c.id))
        awarded=True
    db.commit()
    return {'status':'approved','reward_awarded':awarded,'stamps':membership.stamps}

@app.post('/v1/merchant/claims/{claim_id}/reject')
def reject_claim(claim_id:str,body:dict|None=None,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    c=db.scalar(select(ReceiptClaim).where(ReceiptClaim.id==claim_id,ReceiptClaim.merchant_id==staff.merchant_id).with_for_update())
    if not c:raise HTTPException(404,'Claim not found')
    if c.status!='pending':raise HTTPException(409,'Claim already processed')
    from .pilot_v06 import approval_guard
    approval_guard(db,c,staff)
    c.status='rejected'
    from .models_v06 import ReceiptEvidence
    evidence=db.get(ReceiptEvidence,c.id)
    if evidence and body and isinstance(body.get('reason'),str):
        evidence.rejection_reason=body['reason'].strip()[:300]
    db.commit()
    return {'status':'rejected'}

@app.post('/v1/merchant/rewards/{reward_id}/confirm')
def confirm_reward(reward_id:str,payload:ConfirmIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    # This legacy endpoint had no completed sale reference and no audit ledger.
    # Fail closed rather than redeem rewards outside the reconciliation workflow.
    merchant_check(staff)
    raise HTTPException(409,'Legacy confirmation is disabled. Use /v1/merchant/redemptions/confirm with a completed sale reference.')

@app.post('/v1/merchant/campaign-suggestions')
def suggest_campaign(payload:CampaignGoal,staff:Staff=Depends(merchant_actor)):
    # Intentionally a deterministic draft template, NOT an external AI call.
    # Replace behind an interface later, with budget limits, moderation, and approvals.
    goal=payload.goal.strip()
    return {'generator':'template','title':'Local Rewards Week',
            'goal':goal,'message':'Discover our latest loyalty reward on Pruvs. Visit us and earn stamps toward your next reward.',
            'requires_merchant_approval':True}

@app.get('/v1/merchant/campaigns')
def campaigns(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    return [campaign_json(c) for c in db.scalars(select(Campaign).where(Campaign.merchant_id==staff.merchant_id)).all()]

@app.post('/v1/merchant/campaigns',status_code=201)
def create_campaign(payload:CampaignIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    c=Campaign(merchant_id=staff.merchant_id,**payload.model_dump(),status='draft',generator='template')
    db.add(c);db.commit();db.refresh(c)
    return campaign_json(c)

@app.get('/v1/discover')
def discover(latitude:float|None=Query(default=None,ge=-90,le=90),longitude:float|None=Query(default=None,ge=-180,le=180),
             radius_km:float=Query(default=10,gt=0,le=50),db:Session=Depends(get_db)):
    if (latitude is None)!=(longitude is None):raise HTTPException(422,'Both coordinates required')
    published=db.scalars(select(Program).where(Program.status=='published')).all()
    results=[]
    eligibility={}
    for p in published:
        s=db.get(Store,p.store_id)
        m=db.get(Merchant,p.merchant_id)
        if not program_is_discoverable(p,m,s):continue
        campaign=campaign_availability(db,p)
        if not campaign['available']:continue
        distance=dist_km(latitude,longitude,s.latitude,s.longitude) if latitude is not None else None
        if distance is not None and distance>radius_km:continue
        if p.id not in eligibility:
            from .pilot_readiness_v069 import merchant_acquisition_ready
            eligibility[p.id]=merchant_acquisition_ready(db,p.merchant_id,p.id)
        if not eligibility[p.id]:continue
        results.append({'merchant_id':m.id,'merchant_name':m.name,'store':store_json(s,db=db),
                        'program':program_json(p),'receipt_pilot_allowed':eligibility[p.id],
                        'campaign_expires_at':campaign['campaign_expires_at'],
                        'distance_km':round(distance,2) if distance is not None else None})
    return sorted(results,key=lambda r:(r['distance_km'] is None,r['distance_km'] or 0))[:100]

@app.post('/v1/customer/programs/{program_id}/join')
def join_program(program_id:str,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    p=db.get(Program,program_id)
    merchant=db.get(Merchant,p.merchant_id) if p else None
    store=db.get(Store,p.store_id) if p else None
    if not program_is_discoverable(p,merchant,store) or not campaign_accepts_new_activity(db,p):
        raise HTTPException(404,'Program not available')
    existing=db.scalar(select(Membership).where(Membership.consumer_id==consumer_id,Membership.program_id==program_id))
    if existing:return {'membership_id':existing.id,'stamps':existing.stamps,'already_joined':True}
    from .pilot_readiness_v069 import merchant_acquisition_ready
    if not merchant_acquisition_ready(db,p.merchant_id,p.id):
        raise HTTPException(409,detail={'code':'PROGRAM_RECEIPT_APPROVAL_REQUIRED',
            'message':'Receipt rewards are not active for this exact loyalty program and location.',
            'program_id':p.id,'store_id':p.store_id})
    membership=Membership(consumer_id=consumer_id,program_id=program_id)
    db.add(membership)
    try:db.commit()
    except IntegrityError:
        db.rollback()
        membership=db.scalar(select(Membership).where(Membership.consumer_id==consumer_id,Membership.program_id==program_id))
        if not membership:raise
        return {'membership_id':membership.id,'stamps':membership.stamps,'already_joined':True}
    return {'membership_id':membership.id,'stamps':0,'already_joined':False}


class LeaveProgramIn(BaseModel):
    # Explicit approval is mandatory when any receipt or reward value is forfeited.
    confirm_forfeit: bool = False


@app.post('/v1/customer/programs/{program_id}/leave')
def leave_program(program_id:str,body:LeaveProgramIn|None=None,
                  consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    membership=db.scalar(select(Membership).where(
        Membership.consumer_id==consumer_id,
        Membership.program_id==program_id).with_for_update())
    if not membership:
        return {'left':True,'already_left':True}
    # Preserve claim rows and their globally unique receipt identifiers forever
    # for deduplication/audit. They cannot be transferred to another campaign.
    pending=db.scalars(select(ReceiptClaim).where(
        ReceiptClaim.consumer_id==consumer_id,
        ReceiptClaim.program_id==program_id,
        ReceiptClaim.status=='pending').with_for_update()).all()
    active_rewards=db.scalars(select(Reward).where(
        Reward.consumer_id==consumer_id,
        Reward.program_id==program_id,
        Reward.status.in_(('available','reserved'))).with_for_update()).all()
    if (membership.stamps or pending or active_rewards) and not (body and body.confirm_forfeit is True):
        raise HTTPException(409,'Leaving forfeits stamps, pending receipts and unused rewards. Confirm the warning to continue.')
    for claim in pending:
        claim.status='cancelled'
    for reward in active_rewards:
        reward.status='forfeited'
        reward.redemption_code=None
        reward.reserved_until=None
    forfeited={'stamps':membership.stamps,'pending_receipts':len(pending),
               'unused_rewards':len(active_rewards)}
    db.delete(membership)
    db.commit()
    return {'left':True,'already_left':False,'forfeited':forfeited,
            'message':'Receipt links remain permanently used and cannot be submitted to other programs.'}


@app.post('/v1/customer/claims',status_code=201)
def claim_receipt(payload:ReceiptProofIn,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    from .pilot_enrollment_v0612 import db_mode_enabled
    if db_mode_enabled():
        raise HTTPException(409,'Use the consented receipt verification pilot. Legacy direct claims are disabled.')
    p=db.get(Program,payload.program_id)
    if not p or p.status!='published' or not campaign_accepts_new_activity(db,p):raise HTTPException(404,'Program not available')
    proof=decode(payload.receipt_proof,settings.pruvs_bridge_secret,'pruvs-core','pruvs-business','receipt_proof')
    if proof.get('sub')!=consumer_id or proof.get('store_id')!=p.store_id or proof.get('currency')!=p.currency:
        raise HTTPException(403,'Receipt proof does not match customer or store')
    amount=proof.get('amount_minor')
    if type(amount) is not int or amount<p.min_purchase_minor or amount<=0:
        raise HTTPException(422,'Receipt is not eligible for this program')
    if not isinstance(proof.get('receipt_id'),str) or not proof['receipt_id']:
        raise HTTPException(422,'Missing receipt reference')
    membership=db.scalar(select(Membership).where(Membership.consumer_id==consumer_id,Membership.program_id==p.id))
    if not membership:raise HTTPException(403,'Join this program first')
    c=ReceiptClaim(merchant_id=p.merchant_id,program_id=p.id,consumer_id=consumer_id,
                   external_receipt_id=proof['receipt_id'],amount_minor=amount,source_system='pruvs',status='pending')
    db.add(c)
    try:db.commit()
    except IntegrityError as e:
        db.rollback();raise HTTPException(409,'Receipt already submitted') from e
    db.refresh(c)
    return {'claim_id':c.id,'status':'pending','message':'Merchant verification required before earning stamps'}

@app.get('/v1/customer/memberships')
def customer_memberships(consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    from .wallet_reads_v068 import membership_rows
    return {'memberships':membership_rows(db,consumer_id)}

@app.get('/v1/customer/wallet')
def wallet(consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    from .wallet_reads_v068 import membership_rows, reward_rows
    return {'memberships':membership_rows(db,consumer_id),
            'rewards':reward_rows(db,consumer_id)}

@app.post('/v1/customer/rewards/{reward_id}/reserve')
def reserve_reward(reward_id:str,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    # Serialize repeat taps and concurrent requests with the cashier's confirmation.
    r=db.scalar(select(Reward).where(Reward.id==reward_id,Reward.consumer_id==consumer_id)
                .with_for_update().execution_options(populate_existing=True))
    if not r:raise HTTPException(404,'Reward not found')
    if r.status=='reserved':
        expiry=aware(r.reserved_until)
        if expiry and expiry>utcnow() and r.redemption_code:
            return {'reward_id':r.id,'code':r.redemption_code,'expires_at':expiry.isoformat()}
        r.status='available'
    if r.status!='available':raise HTTPException(409,'Reward already used')
    r.status='reserved';r.redemption_code=secrets.token_hex(6).upper();r.reserved_until=utcnow()+timedelta(minutes=10)
    db.commit()
    return {'reward_id':r.id,'code':r.redemption_code,'expires_at':aware(r.reserved_until).isoformat()}

@app.post('/v1/merchant/redemptions/lookup')
def lookup_redemption(payload:ConfirmIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    r=db.scalar(select(Reward).where(Reward.redemption_code==payload.code.upper(),Reward.merchant_id==staff.merchant_id))
    if not r or r.status!='reserved' or not aware(r.reserved_until) or aware(r.reserved_until)<=utcnow():
        raise HTTPException(404,'Active reward code not found')
    p=db.get(Program,r.program_id)
    return {'reward_id':r.id,'program_id':p.id,'program_title':p.title,'reward_minor':p.reward_minor,
            'currency':p.currency,'expires_at':aware(r.reserved_until).isoformat(),
            'message':'Apply discount in fiscal checkout first, then confirm redemption after completed sale.'}

PURCHASE_REFERENCE_PREFIX='pruvs-purchase:'

class RedemptionSaleIn(ConfirmIn):
    sale_reference:str|None=Field(default=None,min_length=3,max_length=120)
    purchase_code:str|None=Field(default=None,pattern=r'^[A-Fa-f0-9]{24}

@app.post('/v1/merchant/redemptions/confirm')
def confirm_redemption_code(payload:RedemptionSaleIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Mark a reward redeemed only after a completed merchant sale; record the applied discount."""
    merchant_check(staff)
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    code=payload.code.upper()
    r=db.scalar(select(Reward).where(Reward.redemption_code==code,
                Reward.merchant_id==staff.merchant_id).with_for_update().execution_options(populate_existing=True))
    if not r or r.status!='reserved' or not aware(r.reserved_until) or aware(r.reserved_until)<=utcnow():
        raise HTTPException(409,'Invalid or expired redemption')
    if payload.reward_id is not None and payload.reward_id!=r.id:
        raise HTTPException(409,'Voucher changed. Verify it again.')
    program=owned(db,Program,r.program_id,staff.merchant_id)
    if payload.sale_amount_minor<program.reward_minor:
        raise HTTPException(422,'Sale amount must cover the discount amount.')
    if bool(payload.purchase_code)==bool(payload.sale_reference):
        raise HTTPException(422,'Select either a verified purchase code or a fiscal receipt reference.')
    if payload.purchase_code:
        purchase,receipt=verified_checkout_purchase(db,staff,r,payload.purchase_code)
        if payload.sale_amount_minor!=purchase.amount_minor:
            raise HTTPException(422,'Sale amount does not match the verified purchase code.')
    else:
        receipt=payload.sale_reference.strip()
        if len(receipt)<3 or receipt.lower().startswith(PURCHASE_REFERENCE_PREFIX):
            raise HTTPException(422,'Completed fiscal receipt reference is required.')
    if db.scalar(select(DiscountRedemption.id).where(DiscountRedemption.reward_id==r.id)):
        raise HTTPException(409,'This reward has already been reconciled.')
    record=DiscountRedemption(reward_id=r.id,merchant_id=staff.merchant_id,
        program_id=program.id,source_claim_id=r.source_claim_id,
        consumer_id=r.consumer_id,staff_id=staff.id,sale_reference=receipt,
        sale_amount_minor=payload.sale_amount_minor,discount_minor=program.reward_minor,
        currency=program.currency,verification_source='merchant_attested',created_at=utcnow())
    db.add(record)
    r.status='redeemed';r.redemption_code=None;r.reserved_until=None;r.redeemed_at=utcnow()
    # A completed voucher should make a finished program joinable again.
    # Flush because Business sessions use autoflush=False: otherwise the
    # redeemed voucher would still appear as 'reserved' in the safety query.
    from .loyalty_cycles_v0618 import close_completed_cycle
    try:
        db.flush()
        ready_to_rejoin=close_completed_cycle(
            db,consumer_id=r.consumer_id,program_id=r.program_id
        )
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Duplicate or already reconciled redemption') from None
    return {'status':'redeemed','reward_id':r.id,'reconciliation_id':record.id,
            'discount_minor':record.discount_minor,'currency':record.currency,
            'verification_source':'merchant_attested',
            'can_join_again':ready_to_rejoin}

def source_claim_match():
    return ((ReceiptClaim.id==DiscountRedemption.source_claim_id)
            & (ReceiptClaim.merchant_id==DiscountRedemption.merchant_id)
            & (ReceiptClaim.consumer_id==DiscountRedemption.consumer_id))

def redemption_page(db,*scope,limit,offset=0):
    ledger=DiscountRedemption
    query=(select(ledger,Merchant.name,Program.title,Store.name,Store.address,ReceiptClaim.external_receipt_id)
           .select_from(ledger)
           .outerjoin(Merchant,Merchant.id==ledger.merchant_id)
           .outerjoin(Program,(Program.id==ledger.program_id)&(Program.merchant_id==ledger.merchant_id))
           .outerjoin(Store,(Store.id==Program.store_id)&(Store.merchant_id==ledger.merchant_id))
           .outerjoin(ReceiptClaim,source_claim_match())
           .where(*scope).order_by(ledger.created_at.desc(),ledger.id.desc()).offset(offset).limit(limit))
    return [redemption_json(*record) for record in db.execute(query)]

def redemption_json(row,merchant_name,title,store_name,address,source_ref):
    return {'id':row.id,'reward_id':row.reward_id,'program_id':row.program_id,
            'merchant_name':merchant_name,
            'program_title':title,
            'program_store_name':store_name,
            'program_store_address':address,
            'source_receipt_ref':source_ref,
            'sale_reference':row.sale_reference,'sale_reference_type':'verified_purchase_code' if row.sale_reference.startswith(PURCHASE_REFERENCE_PREFIX) else 'merchant_reference','sale_amount_minor':row.sale_amount_minor,
            'discount_minor':row.discount_minor,'currency':row.currency,
            'verification_source':row.verification_source,'created_at':row.created_at.isoformat()}

@app.get('/v1/merchant/redemptions/reconciliation')
def merchant_reconciliation(limit:int=Query(100,ge=1,le=500),staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    scope=DiscountRedemption.merchant_id==staff.merchant_id
    rows=redemption_page(db,scope,limit=limit)
    totals=db.execute(select(DiscountRedemption.currency,func.count(DiscountRedemption.id),
                      func.sum(DiscountRedemption.discount_minor)).where(scope)
                      .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency))
    return {'rows':rows,
            'totals':[{'currency':currency,'count':count,'discount_minor':int(amount)}
                      for currency,count,amount in totals],
            # Preserve the legacy page subtotal only when its unit is unambiguous.
            'total_discount_minor':sum(r['discount_minor'] for r in rows)
                if len({r['currency'] for r in rows})<=1 else None,
            'verification_source':'merchant_attested',
            'notice':'These records document merchant-confirmed discounts, not independently verified POS settlement.'}

@app.get('/v1/merchant/redemptions/reconciliation.csv')
def merchant_reconciliation_csv(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    rows=db.execute(select(DiscountRedemption,ReceiptClaim.external_receipt_id)
        .outerjoin(ReceiptClaim,source_claim_match()).where(DiscountRedemption.merchant_id==staff.merchant_id)
        .order_by(DiscountRedemption.created_at.desc(),DiscountRedemption.id.desc()).limit(1000))
    out=StringIO();writer=csv.writer(out)
    writer.writerow(['reconciliation_id','reward_id','program_id','source_receipt_ref','merchant_sale_reference',
                     'sale_amount_minor','discount_minor','currency','verified_by','verified_at','verification_source'])
    for row,source_ref in rows:
        # Prefix untrusted spreadsheet fields to avoid CSV formula injection.
        safe=lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
        writer.writerow([row.id,row.reward_id,row.program_id,safe(source_ref or ''),
                         safe(row.sale_reference),row.sale_amount_minor,row.discount_minor,row.currency,
                         row.staff_id,row.created_at.isoformat(),row.verification_source])
    return Response(out.getvalue(),media_type='text/csv',headers={
        'Content-Disposition':'attachment; filename="pruvs-business-reconciliation.csv"',
        'Cache-Control':'no-store'})

@app.get('/v1/customer/voucher-purchases')
def customer_voucher_purchases(offset:int=Query(0,ge=0),consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    # The ledger is authoritative. Never estimate from current campaign values or unused rewards.
    scope=(DiscountRedemption.consumer_id==consumer_id,
           DiscountRedemption.verification_source=='merchant_attested',
           DiscountRedemption.discount_minor>0,
           DiscountRedemption.sale_amount_minor>=DiscountRedemption.discount_minor)
    totals=db.execute(select(DiscountRedemption.currency,
        func.count(DiscountRedemption.id),func.sum(DiscountRedemption.discount_minor),
        func.sum(DiscountRedemption.sale_amount_minor)).where(*scope)
        .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency)).all()
    rows=redemption_page(db,*scope,offset=offset,limit=50)
    total_count=sum(int(row[1]) for row in totals)
    return {'totals':[{'currency':row[0],'count':int(row[1]),'discount_minor':int(row[2]),
                       'sale_amount_minor':int(row[3])} for row in totals],
            'count':total_count,'rows':rows,
            'next_offset':offset+len(rows) if len(rows)==50 and offset+len(rows)<total_count else None}

@app.get('/v1/customer/redemptions')
def customer_redemptions(consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    return redemption_page(db,DiscountRedemption.consumer_id==consumer_id,limit=100)


# Demo-only bridge simulator. Do not enable outside local development.
# Real Pruvs sessions and receipt ownership must be provided by Pruvs Core
# through a separately reviewed, server-side integration.

def require_local_demo(request:Request):
    cfg=get_settings()
    if cfg.app_env!='development' or not cfg.enable_demo_sandbox:
        raise HTTPException(404,'Demo sandbox is disabled')
    if request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        raise HTTPException(404,'Demo sandbox is local-only')

@app.post('/v1/dev/customer/session')
def dev_customer_session(request:Request, staff:Staff=Depends(merchant_actor)):
    require_local_demo(request)
    from .bridge import issue_session_token
    customer_id='demo-customer-'+staff.merchant_id
    return {'access_token':issue_session_token(customer_id), 'customer_id':customer_id,
            'merchant_id':staff.merchant_id,'demo_only':True}

@app.post('/v1/dev/receipt-proof')
def dev_receipt_proof(payload:DemoReceiptIn,request:Request,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    require_local_demo(request)
    from .bridge import issue_receipt_proof
    p=owned(db,Program,payload.program_id,staff.merchant_id)
    if p.status!='published':raise HTTPException(409,'Program is not published')
    if payload.amount_minor < p.min_purchase_minor:
        raise HTTPException(422,'Demo receipt below qualifying purchase amount')
    demo_receipt_id='sandbox-'+secrets.token_hex(16)
    return {'receipt_id':demo_receipt_id,'receipt_proof':issue_receipt_proof(
                'demo-customer-'+staff.merchant_id,demo_receipt_id,p.store_id,payload.amount_minor,p.currency),
            'warning':'SIMULATED receipt: not a fiscal transaction or Pruvs Core scan'}

from .pilot_v05 import program_is_discoverable, router as pilot_v05_router
app.include_router(pilot_v05_router)

from .pilot_v06 import router as pilot_v06_router
app.include_router(pilot_v06_router)

from .pilot_v12 import router as pilot_v12_router
app.include_router(pilot_v12_router)

# Same-origin merchant UI is opt-in; register only after every API router.
from .ui_host import mount_business_ui
mount_business_ui(app)
)
    reward_id:str|None=Field(default=None,max_length=36)
    sale_amount_minor:int=Field(ge=1,le=10_000_000)

def verified_checkout_purchase(db,staff,reward,code):
    from .pilot_v05 import pilot_enabled
    pilot_enabled()
    digest=hashlib.sha256(code.upper().encode('ascii')).hexdigest()
    purchase=db.scalar(select(PurchaseCode).where(
        PurchaseCode.code_hash==digest,PurchaseCode.merchant_id==staff.merchant_id,
        PurchaseCode.program_id==reward.program_id).with_for_update())
    if not purchase or aware(purchase.expires_at)<=utcnow():
        raise HTTPException(422,'Purchase code is invalid or expired for this program.')
    if purchase.claim_id:
        claim=db.get(ReceiptClaim,purchase.claim_id)
        if not claim or claim.consumer_id!=reward.consumer_id or claim.merchant_id!=staff.merchant_id:
            raise HTTPException(422,'Purchase code is linked to a different customer.')
    reference=PURCHASE_REFERENCE_PREFIX+purchase.id
    if db.scalar(select(DiscountRedemption.id).where(
        DiscountRedemption.merchant_id==staff.merchant_id,
        (DiscountRedemption.sale_reference==reference) |
        (func.upper(DiscountRedemption.sale_reference)==code.upper())).limit(1)):
        raise HTTPException(409,'Purchase code was already used for a voucher checkout.')
    return purchase,reference

class CheckoutPurchaseIn(ConfirmIn):
    purchase_code:str=Field(pattern=r'^[A-Fa-f0-9]{24}

@app.post('/v1/merchant/redemptions/confirm')
def confirm_redemption_code(payload:RedemptionSaleIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Mark a reward redeemed only after a completed merchant sale; record the applied discount."""
    merchant_check(staff)
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    code=payload.code.upper()
    r=db.scalar(select(Reward).where(Reward.redemption_code==code,
                Reward.merchant_id==staff.merchant_id).with_for_update().execution_options(populate_existing=True))
    if not r or r.status!='reserved' or not aware(r.reserved_until) or aware(r.reserved_until)<=utcnow():
        raise HTTPException(409,'Invalid or expired redemption')
    program=owned(db,Program,r.program_id,staff.merchant_id)
    if payload.sale_amount_minor<program.reward_minor:
        raise HTTPException(422,'Sale amount must cover the discount amount.')
    receipt=payload.sale_reference.strip()
    if len(receipt)<3:raise HTTPException(422,'Completed sale reference is required.')
    if db.scalar(select(DiscountRedemption.id).where(DiscountRedemption.reward_id==r.id)):
        raise HTTPException(409,'This reward has already been reconciled.')
    record=DiscountRedemption(reward_id=r.id,merchant_id=staff.merchant_id,
        program_id=program.id,source_claim_id=r.source_claim_id,
        consumer_id=r.consumer_id,staff_id=staff.id,sale_reference=receipt,
        sale_amount_minor=payload.sale_amount_minor,discount_minor=program.reward_minor,
        currency=program.currency,verification_source='merchant_attested',created_at=utcnow())
    db.add(record)
    r.status='redeemed';r.redemption_code=None;r.reserved_until=None;r.redeemed_at=utcnow()
    # A completed voucher should make a finished program joinable again.
    # Flush because Business sessions use autoflush=False: otherwise the
    # redeemed voucher would still appear as 'reserved' in the safety query.
    from .loyalty_cycles_v0618 import close_completed_cycle
    try:
        db.flush()
        ready_to_rejoin=close_completed_cycle(
            db,consumer_id=r.consumer_id,program_id=r.program_id
        )
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Duplicate or already reconciled redemption') from None
    return {'status':'redeemed','reward_id':r.id,'reconciliation_id':record.id,
            'discount_minor':record.discount_minor,'currency':record.currency,
            'verification_source':'merchant_attested',
            'can_join_again':ready_to_rejoin}

def source_claim_match():
    return ((ReceiptClaim.id==DiscountRedemption.source_claim_id)
            & (ReceiptClaim.merchant_id==DiscountRedemption.merchant_id)
            & (ReceiptClaim.consumer_id==DiscountRedemption.consumer_id))

def redemption_page(db,*scope,limit,offset=0):
    ledger=DiscountRedemption
    query=(select(ledger,Merchant.name,Program.title,Store.name,Store.address,ReceiptClaim.external_receipt_id)
           .select_from(ledger)
           .outerjoin(Merchant,Merchant.id==ledger.merchant_id)
           .outerjoin(Program,(Program.id==ledger.program_id)&(Program.merchant_id==ledger.merchant_id))
           .outerjoin(Store,(Store.id==Program.store_id)&(Store.merchant_id==ledger.merchant_id))
           .outerjoin(ReceiptClaim,source_claim_match())
           .where(*scope).order_by(ledger.created_at.desc(),ledger.id.desc()).offset(offset).limit(limit))
    return [redemption_json(*record) for record in db.execute(query)]

def redemption_json(row,merchant_name,title,store_name,address,source_ref):
    return {'id':row.id,'reward_id':row.reward_id,'program_id':row.program_id,
            'merchant_name':merchant_name,
            'program_title':title,
            'program_store_name':store_name,
            'program_store_address':address,
            'source_receipt_ref':source_ref,
            'sale_reference':row.sale_reference,'sale_amount_minor':row.sale_amount_minor,
            'discount_minor':row.discount_minor,'currency':row.currency,
            'verification_source':row.verification_source,'created_at':row.created_at.isoformat()}

@app.get('/v1/merchant/redemptions/reconciliation')
def merchant_reconciliation(limit:int=Query(100,ge=1,le=500),staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    scope=DiscountRedemption.merchant_id==staff.merchant_id
    rows=redemption_page(db,scope,limit=limit)
    totals=db.execute(select(DiscountRedemption.currency,func.count(DiscountRedemption.id),
                      func.sum(DiscountRedemption.discount_minor)).where(scope)
                      .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency))
    return {'rows':rows,
            'totals':[{'currency':currency,'count':count,'discount_minor':int(amount)}
                      for currency,count,amount in totals],
            # Preserve the legacy page subtotal only when its unit is unambiguous.
            'total_discount_minor':sum(r['discount_minor'] for r in rows)
                if len({r['currency'] for r in rows})<=1 else None,
            'verification_source':'merchant_attested',
            'notice':'These records document merchant-confirmed discounts, not independently verified POS settlement.'}

@app.get('/v1/merchant/redemptions/reconciliation.csv')
def merchant_reconciliation_csv(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    rows=db.execute(select(DiscountRedemption,ReceiptClaim.external_receipt_id)
        .outerjoin(ReceiptClaim,source_claim_match()).where(DiscountRedemption.merchant_id==staff.merchant_id)
        .order_by(DiscountRedemption.created_at.desc(),DiscountRedemption.id.desc()).limit(1000))
    out=StringIO();writer=csv.writer(out)
    writer.writerow(['reconciliation_id','reward_id','program_id','source_receipt_ref','merchant_sale_reference',
                     'sale_amount_minor','discount_minor','currency','verified_by','verified_at','verification_source'])
    for row,source_ref in rows:
        # Prefix untrusted spreadsheet fields to avoid CSV formula injection.
        safe=lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
        writer.writerow([row.id,row.reward_id,row.program_id,safe(source_ref or ''),
                         safe(row.sale_reference),row.sale_amount_minor,row.discount_minor,row.currency,
                         row.staff_id,row.created_at.isoformat(),row.verification_source])
    return Response(out.getvalue(),media_type='text/csv',headers={
        'Content-Disposition':'attachment; filename="pruvs-business-reconciliation.csv"',
        'Cache-Control':'no-store'})

@app.get('/v1/customer/voucher-purchases')
def customer_voucher_purchases(offset:int=Query(0,ge=0),consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    # The ledger is authoritative. Never estimate from current campaign values or unused rewards.
    scope=(DiscountRedemption.consumer_id==consumer_id,
           DiscountRedemption.verification_source=='merchant_attested',
           DiscountRedemption.discount_minor>0,
           DiscountRedemption.sale_amount_minor>=DiscountRedemption.discount_minor)
    totals=db.execute(select(DiscountRedemption.currency,
        func.count(DiscountRedemption.id),func.sum(DiscountRedemption.discount_minor),
        func.sum(DiscountRedemption.sale_amount_minor)).where(*scope)
        .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency)).all()
    rows=redemption_page(db,*scope,offset=offset,limit=50)
    total_count=sum(int(row[1]) for row in totals)
    return {'totals':[{'currency':row[0],'count':int(row[1]),'discount_minor':int(row[2]),
                       'sale_amount_minor':int(row[3])} for row in totals],
            'count':total_count,'rows':rows,
            'next_offset':offset+len(rows) if len(rows)==50 and offset+len(rows)<total_count else None}

@app.get('/v1/customer/redemptions')
def customer_redemptions(consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    return redemption_page(db,DiscountRedemption.consumer_id==consumer_id,limit=100)


# Demo-only bridge simulator. Do not enable outside local development.
# Real Pruvs sessions and receipt ownership must be provided by Pruvs Core
# through a separately reviewed, server-side integration.

def require_local_demo(request:Request):
    cfg=get_settings()
    if cfg.app_env!='development' or not cfg.enable_demo_sandbox:
        raise HTTPException(404,'Demo sandbox is disabled')
    if request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        raise HTTPException(404,'Demo sandbox is local-only')

@app.post('/v1/dev/customer/session')
def dev_customer_session(request:Request, staff:Staff=Depends(merchant_actor)):
    require_local_demo(request)
    from .bridge import issue_session_token
    customer_id='demo-customer-'+staff.merchant_id
    return {'access_token':issue_session_token(customer_id), 'customer_id':customer_id,
            'merchant_id':staff.merchant_id,'demo_only':True}

@app.post('/v1/dev/receipt-proof')
def dev_receipt_proof(payload:DemoReceiptIn,request:Request,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    require_local_demo(request)
    from .bridge import issue_receipt_proof
    p=owned(db,Program,payload.program_id,staff.merchant_id)
    if p.status!='published':raise HTTPException(409,'Program is not published')
    if payload.amount_minor < p.min_purchase_minor:
        raise HTTPException(422,'Demo receipt below qualifying purchase amount')
    demo_receipt_id='sandbox-'+secrets.token_hex(16)
    return {'receipt_id':demo_receipt_id,'receipt_proof':issue_receipt_proof(
                'demo-customer-'+staff.merchant_id,demo_receipt_id,p.store_id,payload.amount_minor,p.currency),
            'warning':'SIMULATED receipt: not a fiscal transaction or Pruvs Core scan'}

from .pilot_v05 import program_is_discoverable, router as pilot_v05_router
app.include_router(pilot_v05_router)

from .pilot_v06 import router as pilot_v06_router
app.include_router(pilot_v06_router)

from .pilot_v12 import router as pilot_v12_router
app.include_router(pilot_v12_router)

# Same-origin merchant UI is opt-in; register only after every API router.
from .ui_host import mount_business_ui
mount_business_ui(app)
)

@app.post('/v1/merchant/redemptions/purchase-preview')
def checkout_purchase_preview(payload:CheckoutPurchaseIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    merchant_check(staff)
    r=db.scalar(select(Reward).where(Reward.redemption_code==payload.code.upper(),
          Reward.merchant_id==staff.merchant_id,Reward.status=='reserved'))
    if not r or not aware(r.reserved_until) or aware(r.reserved_until)<=utcnow():
        raise HTTPException(409,'Invalid or expired redemption')
    purchase,_=verified_checkout_purchase(db,staff,r,payload.purchase_code)
    program=owned(db,Program,r.program_id,staff.merchant_id)
    return {'program_id':program.id,'amount_minor':purchase.amount_minor,'currency':program.currency}

@app.get('/v1/merchant/redemptions/status/{reward_id}')
def redemption_status(reward_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Read-only recovery even after the one-time voucher code has been erased."""
    merchant_check(staff)
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    r=db.scalar(select(Reward).where(Reward.id==reward_id,Reward.merchant_id==staff.merchant_id)
                .with_for_update().execution_options(populate_existing=True))
    if not r:raise HTTPException(404,'Reward not found')
    record=db.scalar(select(DiscountRedemption).where(
        DiscountRedemption.reward_id==r.id,DiscountRedemption.merchant_id==staff.merchant_id))
    if record:
        return {'status':'redeemed','reward_id':r.id,'reconciliation_id':record.id,
                'discount_minor':record.discount_minor,'currency':record.currency,
                'sale_amount_minor':record.sale_amount_minor}
    if r.status=='redeemed':
        return {'status':'needs_review','reward_id':r.id}
    return {'status':'not_confirmed','reward_id':r.id,
            'can_retry':r.status=='reserved' and bool(aware(r.reserved_until) and aware(r.reserved_until)>utcnow())}


@app.post('/v1/merchant/redemptions/confirm')
def confirm_redemption_code(payload:RedemptionSaleIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Mark a reward redeemed only after a completed merchant sale; record the applied discount."""
    merchant_check(staff)
    from .pilot_readiness_v069 import require_reward_schema
    require_reward_schema(db)
    code=payload.code.upper()
    r=db.scalar(select(Reward).where(Reward.redemption_code==code,
                Reward.merchant_id==staff.merchant_id).with_for_update().execution_options(populate_existing=True))
    if not r or r.status!='reserved' or not aware(r.reserved_until) or aware(r.reserved_until)<=utcnow():
        raise HTTPException(409,'Invalid or expired redemption')
    program=owned(db,Program,r.program_id,staff.merchant_id)
    if payload.sale_amount_minor<program.reward_minor:
        raise HTTPException(422,'Sale amount must cover the discount amount.')
    receipt=payload.sale_reference.strip()
    if len(receipt)<3:raise HTTPException(422,'Completed sale reference is required.')
    if db.scalar(select(DiscountRedemption.id).where(DiscountRedemption.reward_id==r.id)):
        raise HTTPException(409,'This reward has already been reconciled.')
    record=DiscountRedemption(reward_id=r.id,merchant_id=staff.merchant_id,
        program_id=program.id,source_claim_id=r.source_claim_id,
        consumer_id=r.consumer_id,staff_id=staff.id,sale_reference=receipt,
        sale_amount_minor=payload.sale_amount_minor,discount_minor=program.reward_minor,
        currency=program.currency,verification_source='merchant_attested',created_at=utcnow())
    db.add(record)
    r.status='redeemed';r.redemption_code=None;r.reserved_until=None;r.redeemed_at=utcnow()
    # A completed voucher should make a finished program joinable again.
    # Flush because Business sessions use autoflush=False: otherwise the
    # redeemed voucher would still appear as 'reserved' in the safety query.
    from .loyalty_cycles_v0618 import close_completed_cycle
    try:
        db.flush()
        ready_to_rejoin=close_completed_cycle(
            db,consumer_id=r.consumer_id,program_id=r.program_id
        )
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Duplicate or already reconciled redemption') from None
    return {'status':'redeemed','reward_id':r.id,'reconciliation_id':record.id,
            'discount_minor':record.discount_minor,'currency':record.currency,
            'verification_source':'merchant_attested',
            'can_join_again':ready_to_rejoin}

def source_claim_match():
    return ((ReceiptClaim.id==DiscountRedemption.source_claim_id)
            & (ReceiptClaim.merchant_id==DiscountRedemption.merchant_id)
            & (ReceiptClaim.consumer_id==DiscountRedemption.consumer_id))

def redemption_page(db,*scope,limit,offset=0):
    ledger=DiscountRedemption
    query=(select(ledger,Merchant.name,Program.title,Store.name,Store.address,ReceiptClaim.external_receipt_id)
           .select_from(ledger)
           .outerjoin(Merchant,Merchant.id==ledger.merchant_id)
           .outerjoin(Program,(Program.id==ledger.program_id)&(Program.merchant_id==ledger.merchant_id))
           .outerjoin(Store,(Store.id==Program.store_id)&(Store.merchant_id==ledger.merchant_id))
           .outerjoin(ReceiptClaim,source_claim_match())
           .where(*scope).order_by(ledger.created_at.desc(),ledger.id.desc()).offset(offset).limit(limit))
    return [redemption_json(*record) for record in db.execute(query)]

def redemption_json(row,merchant_name,title,store_name,address,source_ref):
    return {'id':row.id,'reward_id':row.reward_id,'program_id':row.program_id,
            'merchant_name':merchant_name,
            'program_title':title,
            'program_store_name':store_name,
            'program_store_address':address,
            'source_receipt_ref':source_ref,
            'sale_reference':row.sale_reference,'sale_amount_minor':row.sale_amount_minor,
            'discount_minor':row.discount_minor,'currency':row.currency,
            'verification_source':row.verification_source,'created_at':row.created_at.isoformat()}

@app.get('/v1/merchant/redemptions/reconciliation')
def merchant_reconciliation(limit:int=Query(100,ge=1,le=500),staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    scope=DiscountRedemption.merchant_id==staff.merchant_id
    rows=redemption_page(db,scope,limit=limit)
    totals=db.execute(select(DiscountRedemption.currency,func.count(DiscountRedemption.id),
                      func.sum(DiscountRedemption.discount_minor)).where(scope)
                      .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency))
    return {'rows':rows,
            'totals':[{'currency':currency,'count':count,'discount_minor':int(amount)}
                      for currency,count,amount in totals],
            # Preserve the legacy page subtotal only when its unit is unambiguous.
            'total_discount_minor':sum(r['discount_minor'] for r in rows)
                if len({r['currency'] for r in rows})<=1 else None,
            'verification_source':'merchant_attested',
            'notice':'These records document merchant-confirmed discounts, not independently verified POS settlement.'}

@app.get('/v1/merchant/redemptions/reconciliation.csv')
def merchant_reconciliation_csv(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    rows=db.execute(select(DiscountRedemption,ReceiptClaim.external_receipt_id)
        .outerjoin(ReceiptClaim,source_claim_match()).where(DiscountRedemption.merchant_id==staff.merchant_id)
        .order_by(DiscountRedemption.created_at.desc(),DiscountRedemption.id.desc()).limit(1000))
    out=StringIO();writer=csv.writer(out)
    writer.writerow(['reconciliation_id','reward_id','program_id','source_receipt_ref','merchant_sale_reference',
                     'sale_amount_minor','discount_minor','currency','verified_by','verified_at','verification_source'])
    for row,source_ref in rows:
        # Prefix untrusted spreadsheet fields to avoid CSV formula injection.
        safe=lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
        writer.writerow([row.id,row.reward_id,row.program_id,safe(source_ref or ''),
                         safe(row.sale_reference),row.sale_amount_minor,row.discount_minor,row.currency,
                         row.staff_id,row.created_at.isoformat(),row.verification_source])
    return Response(out.getvalue(),media_type='text/csv',headers={
        'Content-Disposition':'attachment; filename="pruvs-business-reconciliation.csv"',
        'Cache-Control':'no-store'})

@app.get('/v1/customer/voucher-purchases')
def customer_voucher_purchases(offset:int=Query(0,ge=0),consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    # The ledger is authoritative. Never estimate from current campaign values or unused rewards.
    scope=(DiscountRedemption.consumer_id==consumer_id,
           DiscountRedemption.verification_source=='merchant_attested',
           DiscountRedemption.discount_minor>0,
           DiscountRedemption.sale_amount_minor>=DiscountRedemption.discount_minor)
    totals=db.execute(select(DiscountRedemption.currency,
        func.count(DiscountRedemption.id),func.sum(DiscountRedemption.discount_minor),
        func.sum(DiscountRedemption.sale_amount_minor)).where(*scope)
        .group_by(DiscountRedemption.currency).order_by(DiscountRedemption.currency)).all()
    rows=redemption_page(db,*scope,offset=offset,limit=50)
    total_count=sum(int(row[1]) for row in totals)
    return {'totals':[{'currency':row[0],'count':int(row[1]),'discount_minor':int(row[2]),
                       'sale_amount_minor':int(row[3])} for row in totals],
            'count':total_count,'rows':rows,
            'next_offset':offset+len(rows) if len(rows)==50 and offset+len(rows)<total_count else None}

@app.get('/v1/customer/redemptions')
def customer_redemptions(consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    return redemption_page(db,DiscountRedemption.consumer_id==consumer_id,limit=100)


# Demo-only bridge simulator. Do not enable outside local development.
# Real Pruvs sessions and receipt ownership must be provided by Pruvs Core
# through a separately reviewed, server-side integration.

def require_local_demo(request:Request):
    cfg=get_settings()
    if cfg.app_env!='development' or not cfg.enable_demo_sandbox:
        raise HTTPException(404,'Demo sandbox is disabled')
    if request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        raise HTTPException(404,'Demo sandbox is local-only')

@app.post('/v1/dev/customer/session')
def dev_customer_session(request:Request, staff:Staff=Depends(merchant_actor)):
    require_local_demo(request)
    from .bridge import issue_session_token
    customer_id='demo-customer-'+staff.merchant_id
    return {'access_token':issue_session_token(customer_id), 'customer_id':customer_id,
            'merchant_id':staff.merchant_id,'demo_only':True}

@app.post('/v1/dev/receipt-proof')
def dev_receipt_proof(payload:DemoReceiptIn,request:Request,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    require_local_demo(request)
    from .bridge import issue_receipt_proof
    p=owned(db,Program,payload.program_id,staff.merchant_id)
    if p.status!='published':raise HTTPException(409,'Program is not published')
    if payload.amount_minor < p.min_purchase_minor:
        raise HTTPException(422,'Demo receipt below qualifying purchase amount')
    demo_receipt_id='sandbox-'+secrets.token_hex(16)
    return {'receipt_id':demo_receipt_id,'receipt_proof':issue_receipt_proof(
                'demo-customer-'+staff.merchant_id,demo_receipt_id,p.store_id,payload.amount_minor,p.currency),
            'warning':'SIMULATED receipt: not a fiscal transaction or Pruvs Core scan'}

from .pilot_v05 import program_is_discoverable, router as pilot_v05_router
app.include_router(pilot_v05_router)

from .pilot_v06 import router as pilot_v06_router
app.include_router(pilot_v06_router)

from .pilot_v12 import router as pilot_v12_router
app.include_router(pilot_v12_router)

# Same-origin merchant UI is opt-in; register only after every API router.
from .ui_host import mount_business_ui
mount_business_ui(app)
