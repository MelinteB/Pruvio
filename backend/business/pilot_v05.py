from .campaign_availability import campaign_accepts_new_activity, promotion_is_current, promotion_time_filters
"""Pruvs Business v0.5: scoped merchant promotions and merchant-approved receipt pilot.

No SIBS/POS connectivity; purchase codes are issued manually by merchant staff AFTER checkout.
Only explicit published promotions are publicly discoverable. No OCR-only automatic credits.
"""
import hashlib
import logging
import time
from collections import Counter
import os
import re
import secrets
from urllib.parse import urlsplit
from datetime import timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import get_settings
from .db import get_db
from .models import (DELETED_PROGRAM_STATUS, Merchant, Staff, Store, Program, Membership, ReceiptClaim,
                     Promotion, PurchaseCode, utcnow)
from .models_v0727 import CampaignWidgetUsage
from .security import merchant_actor, customer_actor, decode

router=APIRouter(tags=['Pruvs v0.5 Pilot'])

def can_manage(staff):
    if staff.role not in ('owner','manager'):
        raise HTTPException(403,'Merchant manager role required')

def owned_program(db, staff, program_id):
    p=db.get(Program,program_id)
    if not p or p.merchant_id != staff.merchant_id or p.status == DELETED_PROGRAM_STATUS:
        raise HTTPException(404, 'Program not found')
    return p

def program_is_discoverable(program, merchant, store):
    return bool(
        program and program.status == 'published'
        and merchant and merchant.status == 'active'
        and store and store.active
        and merchant.id == program.merchant_id == store.merchant_id
    )

def aware(dt):
    if dt is None:return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

def campaign_schema_ready(db):
    """Fail closed with a controlled 503 if the staging media migration is missing."""
    from sqlalchemy import inspect
    try:
        inspector = inspect(db.get_bind())
        if not inspector.has_table('loyalty_promotions'):
            raise HTTPException(503,'Campaign media schema is not ready. Apply the reviewed staging migration.')
        columns={c['name'] for c in inspector.get_columns('loyalty_promotions')}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,'Campaign storage database is temporarily unavailable.') from None
    if not {'media_url','media_type','media_alt'}.issubset(columns):
        raise HTTPException(503,'Campaign media schema is not migrated. Contact the staging administrator.')

def pilot_enabled():
    if os.getenv('PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED','false').lower() != 'true':
        raise HTTPException(503,'Receipt verification pilot is not enabled.')

def _promo_google_place_id(db,store):
    if not store:return None
    from .google_places_v0618 import linked_place_id
    return linked_place_id(db,store.id)


def promo_json(p,db,*,now=None,acquisition_ready=None,include_media_keys=False):
    now=now or utcnow()
    program=db.get(Program,p.program_id)
    if program and program.merchant_id != p.merchant_id:
        program=None
    store=db.get(Store,program.store_id) if program else None
    if store and store.merchant_id != p.merchant_id:
        store=None
    merchant=db.get(Merchant,p.merchant_id)
    from .pilot_readiness_v069 import merchant_acquisition_ready
    if acquisition_ready is None:
        acquisition_ready = merchant_acquisition_ready(db,p.merchant_id,p.program_id)
    created=aware(p.created_at)
    published=aware(p.published_at)
    expires=aware(p.expires_at)
    from .campaign_gallery_v0624 import gallery_assets
    assets=gallery_assets(db,p)
    from .media_assets_v0725 import promotion_media_assets
    media_assets=promotion_media_assets(db,p.merchant_id,p.id)
    logo_key=next((asset['media_key'] for asset in media_assets if asset['asset_kind']=='logo'),None)
    logo_url=None
    if logo_key:
        from .media_v067 import bucket_config,media_url as asset_url
        try:logo_url=asset_url(bucket_config(),logo_key)
        except HTTPException:pass
    media_url,media_type=p.media_url,p.media_type
    # Older gallery saves replaced the movie URL with the cover photo, while
    # retaining the merchant-owned render in the durable media registry.
    if assets and media_type not in ('video/mp4','video/webm','image/gif'):
        movie=next((asset for asset in reversed(media_assets)
                    if asset['asset_kind']=='render'
                    and asset['media_key'].startswith('campaigns/'+p.merchant_id+'/renders/')
                    and asset['media_key'].endswith('.mp4')),None)
        if movie:
            from .media_v067 import bucket_config,media_url as asset_url
            try:
                media_url=asset_url(bucket_config(),movie['media_key'])
                media_type='video/mp4'
            except HTTPException:
                pass  # Keep the cover available if storage is unconfigured.
    result={'id':p.id,
            'gallery':assets,
            'created_at':created.isoformat() if created else None,
            'published_at':published.isoformat() if published else None,
            'merchant_name':merchant.name if merchant else '',
            'merchant_logo_url':logo_url,
            'store_latitude':store.latitude if store else None,
            'store_longitude':store.longitude if store else None,
            'google_place_id':_promo_google_place_id(db,store),
            'store_name':store.name if store else '', 'store_address':store.address if store else '',
            'program_id':p.program_id,'program_title':program.title if program else '',
            'stamps_required':program.stamps_required if program else 0,
            'min_purchase_minor':program.min_purchase_minor if program else 0,
            'reward_minor':program.reward_minor if program else 0,
            'currency':program.currency if program else 'RON',
            'headline':p.headline,'message':p.message,'status':p.status,
            'is_live':bool(promotion_is_current(p,now)
                           and program_is_discoverable(program,merchant,store) and acquisition_ready),
            'receipt_activation_ready':bool(acquisition_ready),
            'media_url':media_url,'media_type':media_type,'media_alt':p.media_alt,
            'expires_at':expires.isoformat() if expires else None,
            'duration_days':p.duration_days}
    if include_media_keys:
        result['media_assets']=media_assets
        result['merchant_logo_key']=logo_key
    return result

class CampaignCopyFeedback(BaseModel):
    generated_headline: str=Field(min_length=5,max_length=100)
    generated_message: str=Field(min_length=10,max_length=500)


class PromotionIn(BaseModel):
    program_id: str
    headline: str=Field(min_length=5,max_length=100)
    message: str=Field(min_length=10,max_length=500)
    duration_days: int=Field(default=14,ge=1,le=90)
    media_url: str|None = Field(default=None,max_length=900)
    media_type: str|None = Field(default=None,max_length=40)
    media_alt: str|None = Field(default=None,max_length=160)
    gallery_keys: list[str]|None = Field(default=None,max_length=5)
    media_key: str|None = Field(default=None,max_length=500)
    rendered_media_key: str|None = Field(default=None,max_length=500)
    merchant_logo_key: str|None = Field(default=None,max_length=500)
    ai_feedback: CampaignCopyFeedback|None = None

    @field_validator('headline','message',mode='before')
    @classmethod
    def trim_campaign_copy(cls,value):
        return value.strip() if isinstance(value,str) else value

def campaign_media(payload):
    if not payload.media_url:return None,None,None
    try:
        uri=urlsplit(payload.media_url)
        port=uri.port
    except ValueError:
        raise HTTPException(422,'Campaign asset must use an approved HTTPS media host') from None
    allowed={h.strip().lower() for h in os.getenv('PRUVS_CAMPAIGN_MEDIA_HOSTS','').split(',') if h.strip()}
    if (uri.scheme!='https' or uri.hostname not in allowed or uri.username or uri.password
            or port not in (None,443) or not allowed or not uri.path or uri.fragment):
        raise HTTPException(422,'Campaign asset must use an approved HTTPS media host')
    if payload.media_type not in ('image/jpeg','image/png','image/webp','image/gif','video/mp4','video/webm'):
        raise HTTPException(422,'Campaign image, GIF or video type is unsupported')
    return payload.media_url,payload.media_type,payload.media_alt or ''

@router.get('/v1/merchant/promotions')
def merchant_promotions(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    campaign_schema_ready(db)
    rows=db.scalars(select(Promotion).where(Promotion.merchant_id==staff.merchant_id)
                    .order_by(Promotion.created_at.desc()).limit(100)).all()
    now=utcnow()
    return [promo_json(p,db,now=now,include_media_keys=True) for p in rows]

@router.get('/v1/merchant/promotions/quota')
def merchant_campaign_quota(staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    from .campaign_ai_profiles_v0727 import campaign_quota_json
    return campaign_quota_json(db,staff)

@router.post('/v1/merchant/promotions',status_code=201)
def merchant_create_promo(payload:PromotionIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    campaign_schema_ready(db)
    can_manage(staff)
    program=owned_program(db,staff,payload.program_id)
    if program.status!='published':raise HTTPException(409,'Publish the loyalty program first.')
    from .campaign_gallery_v0624 import validate_gallery, save_gallery
    assets=validate_gallery(db,staff,payload.gallery_keys,payload.media_alt)
    from .campaign_copy_v0624 import validate_campaign_copy
    try:validate_campaign_copy(payload.headline,payload.message)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    media_url,media_type,media_alt=campaign_media(payload)
    if assets and media_type not in ('video/mp4','video/webm','image/gif'):
        media_url,media_type,media_alt=(assets[0][k] for k in ('media_url','media_type','media_alt'))
    # One shared allowance per merchant. Locking the merchant prevents two staff
    # users from racing past the same monthly limit.
    db.scalar(select(Merchant).where(Merchant.id==staff.merchant_id).with_for_update())
    from .campaign_ai_profiles_v0727 import require_widget_quota, record_copy_edit
    month_key=require_widget_quota(db,staff)
    promo=Promotion(merchant_id=staff.merchant_id,program_id=program.id,
                    headline=payload.headline,message=payload.message,
                    media_url=media_url,media_type=media_type,media_alt=media_alt,
                    status='draft',duration_days=payload.duration_days)
    db.add(promo);db.flush()
    db.add(CampaignWidgetUsage(staff_id=staff.id,merchant_id=staff.merchant_id,
        promotion_id=promo.id,month_key=month_key))
    record_copy_edit(db,staff.id,payload.ai_feedback,promo.headline,promo.message)
    if assets:save_gallery(db,promo,assets)
    from .media_assets_v0725 import set_promotion_media
    set_promotion_media(db,staff.merchant_id,promo.id,
        list(payload.gallery_keys or []) + [key for key in (payload.media_key,payload.rendered_media_key) if key])
    if payload.merchant_logo_key:
        from .media_assets_v0725 import set_promotion_logo
        set_promotion_logo(db,staff.merchant_id,promo.id,payload.merchant_logo_key)
    db.commit();db.refresh(promo)
    return promo_json(promo,db,include_media_keys=True)

@router.patch('/v1/merchant/promotions/{promotion_id}')
def update_promotion_draft(promotion_id:str,payload:PromotionIn,
                           staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Allow editing only merchant-owned, unpublished drafts."""
    campaign_schema_ready(db)
    can_manage(staff)
    promo=owned_campaign(db,staff,promotion_id)
    if promo.status!='draft':
        raise HTTPException(409,'Only unpublished drafts may be edited; copy the offer instead.')
    program=owned_program(db,staff,promo.program_id)
    if program.status!='published' or payload.program_id!=promo.program_id:
        raise HTTPException(409,'Keep the original published loyalty program for this draft.')
    from .campaign_gallery_v0624 import validate_gallery, save_gallery, gallery_assets
    assets=(gallery_assets(db,promo) if payload.gallery_keys is None
            else validate_gallery(db,staff,payload.gallery_keys,payload.media_alt))
    from .campaign_copy_v0624 import validate_campaign_copy
    try:validate_campaign_copy(payload.headline,payload.message)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    media_url,media_type,media_alt=campaign_media(payload)
    if assets and media_type not in ('video/mp4','video/webm','image/gif'):
        media_url,media_type,media_alt=(assets[0][k] for k in ('media_url','media_type','media_alt'))
    if payload.gallery_keys is not None:save_gallery(db,promo,assets)
    from .media_assets_v0725 import set_promotion_media
    if payload.model_fields_set.intersection({'gallery_keys','media_key','rendered_media_key'}):
        set_promotion_media(db,staff.merchant_id,promo.id,
            list(payload.gallery_keys or []) + [key for key in (payload.media_key,payload.rendered_media_key) if key])
    if 'merchant_logo_key' in payload.model_fields_set:
        from .media_assets_v0725 import set_promotion_logo
        set_promotion_logo(db,staff.merchant_id,promo.id,payload.merchant_logo_key)
    promo.headline=payload.headline
    promo.message=payload.message
    promo.duration_days=payload.duration_days
    promo.media_url=media_url
    promo.media_type=media_type
    promo.media_alt=media_alt
    from .campaign_ai_profiles_v0727 import record_copy_edit
    record_copy_edit(db,staff.id,payload.ai_feedback,promo.headline,promo.message)
    db.commit()
    return promo_json(promo,db,include_media_keys=True)


@router.post('/v1/merchant/promotions/{promotion_id}/publish')
def publish_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    campaign_schema_ready(db)
    can_manage(staff)
    p=owned_campaign(db,staff,promotion_id)
    if p.status!='draft':raise HTTPException(409,'Only drafts may be published')
    require_single_active_campaign_slot(db,p)
    require_publishable_campaign(db,staff,p)
    now=utcnow()
    p.status='published';p.published_at=now
    p.expires_at=now+timedelta(days=p.duration_days)
    db.commit();return promo_json(p,db,include_media_keys=True)

@router.post('/v1/merchant/promotions/{promotion_id}/republish')
def republish_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),
                        db:Session=Depends(get_db)):
    """Explicitly republish a paused or expired offer without a duplicate draft."""
    campaign_schema_ready(db)
    can_manage(staff)
    p=owned_campaign(db,staff,promotion_id)
    now=utcnow()
    ended=(p.status=='published' and (p.expires_at is None or aware(p.expires_at)<=now))
    if p.status!='paused' and not ended:
        raise HTTPException(409,'Only paused or expired promotions may be republished.')
    require_single_active_campaign_slot(db,p)
    require_publishable_campaign(db,staff,p)
    p.status='published'
    p.published_at=now
    p.expires_at=now+timedelta(days=p.duration_days)
    db.commit()
    return promo_json(p,db,include_media_keys=True)


@router.post('/v1/merchant/promotions/{promotion_id}/unpublish')
def unpublish_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    campaign_schema_ready(db)
    can_manage(staff)
    p=owned_campaign(db,staff,promotion_id)
    if p.status!='published':raise HTTPException(409,'Only live promotions may be unpublished')
    p.status='paused';db.commit();return promo_json(p,db,include_media_keys=True)

def owned_campaign(db:Session,staff:Staff,promotion_id:str)->Promotion:
    promotion=db.scalar(
        select(Promotion)
        .where(Promotion.id==promotion_id, Promotion.merchant_id==staff.merchant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if promotion is None:
        raise HTTPException(404,'Promotion not found')
    return promotion


def require_single_active_campaign_slot(db:Session,promotion:Promotion)->None:
    """Serialize activation and enforce one live customer-facing campaign per location."""
    merchant=db.scalar(select(Merchant).where(
        Merchant.id==promotion.merchant_id,
    ).with_for_update())
    if merchant is None:
        raise HTTPException(409,'The campaign loyalty program is unavailable.')
    program=db.get(Program,promotion.program_id)
    if program is None or program.merchant_id!=promotion.merchant_id:
        raise HTTPException(409,'The campaign loyalty program is unavailable.')
    store=db.get(Store,program.store_id)
    location_name=store.name if store and store.merchant_id==promotion.merchant_id else 'this location'
    now=utcnow()
    active=db.execute(select(Promotion.id,Promotion.headline)
        .join(Program,Program.id==Promotion.program_id)
        .where(
            Promotion.merchant_id==promotion.merchant_id,
            Program.merchant_id==promotion.merchant_id,
            Program.store_id==program.store_id,
            Promotion.status=='published',
            Promotion.expires_at.is_not(None),
            Promotion.expires_at>now,
            Promotion.id!=promotion.id,
        ).limit(1)).first()
    if active:
        campaign_id,headline=active
        raise HTTPException(409,detail={
            'code':'ACTIVE_CAMPAIGN_EXISTS',
            'message':f'A live campaign already exists at {location_name}. Pause it before publishing another campaign there. Campaigns at other locations can remain live.',
            'merchant_id':promotion.merchant_id,
            'location_id':program.store_id,
            'location_name':location_name,
            'active_campaign_id':campaign_id,
            'active_campaign_headline':headline,
            'blockers':[{'type':'campaign','view':'promotions','campaign_id':campaign_id,
                         'program_id':program.id,'location_id':program.store_id,
                         'title':headline,'status':'published','count':1}],
        })


def can_reopen_program(db:Session,staff:Staff,promotion:Promotion)->Program:
    program=owned_program(db,staff,promotion.program_id)
    if program.status!='published':
        raise HTTPException(409,'The linked loyalty program must be published first.')
    return program


def require_publishable_campaign(db:Session,staff:Staff,promotion:Promotion)->None:
    program=can_reopen_program(db,staff,promotion)
    merchant=db.get(Merchant,program.merchant_id)
    store=db.get(Store,program.store_id)
    if not program_is_discoverable(program,merchant,store):
        raise HTTPException(409,'An active merchant and location are required to publish a campaign.')
    # Every current campaign is linked to a published loyalty program whose reward
    # requires merchant-verified qualifying purchases. Keep this gate for those
    # receipt-based rewards and return actionable readiness details to the editor.
    from .pilot_readiness_v069 import acquisition_gate_enabled, merchant_receipt_report
    if acquisition_gate_enabled():
        readiness = merchant_receipt_report(db, staff.merchant_id, program.id)
        if not readiness.get('receipt_review_ready'):
            raise HTTPException(409, detail={
                'code': 'RECEIPT_ACTIVATION_INCOMPLETE',
                'message': 'Receipt rewards are not active for this merchant. The campaign remains a draft. Check the activation checklist under Loyalty.',
                'program_id': program.id,
                'store_id': program.store_id,
                'blocked_by': readiness.get('blocked_by', []),
            })


@router.post('/v1/merchant/promotions/{promotion_id}/reopen')
def reopen_unpublished_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """A paused (unpublished) promotion returns to editable draft state."""
    campaign_schema_ready(db)
    can_manage(staff)
    promotion=owned_campaign(db,staff,promotion_id)
    if promotion.status!='paused':
        raise HTTPException(409,'Only paused promotions may be reopened for editing.')
    owned_program(db,staff,promotion.program_id)
    promotion.status='draft'
    promotion.published_at=None
    promotion.expires_at=None
    db.commit()
    return promo_json(promotion,db,include_media_keys=True)


@router.post('/v1/merchant/promotions/{promotion_id}/archive')
def archive_unpublished_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Archive only unpublished or already-expired promotions. Never silently hide live offers."""
    campaign_schema_ready(db)
    can_manage(staff)
    promotion=owned_campaign(db,staff,promotion_id)
    expired=(
        promotion.status=='published' and promotion.expires_at is not None
        and aware(promotion.expires_at)<=utcnow()
    )
    if promotion.status not in ('draft','paused') and not expired:
        raise HTTPException(409,'Unpublish the live campaign before archiving it.')
    promotion.status='archived'
    db.commit()
    return promo_json(promotion,db,include_media_keys=True)


@router.post('/v1/merchant/promotions/{promotion_id}/restore')
def restore_archived_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Restore an archived offer as a draft; it never republishes automatically."""
    campaign_schema_ready(db)
    can_manage(staff)
    promotion=owned_campaign(db,staff,promotion_id)
    if promotion.status!='archived':
        raise HTTPException(409,'Only archived promotions may be restored.')
    can_reopen_program(db,staff,promotion)
    promotion.status='draft'
    promotion.published_at=None
    promotion.expires_at=None
    db.commit()
    return promo_json(promotion,db,include_media_keys=True)


@router.delete('/v1/merchant/promotions/{promotion_id}')
def delete_archived_promotion(promotion_id:str,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Permanently remove archived creative so empty programs/locations can be retired.

    Customer records are attached to the loyalty program, not the campaign. They
    are deliberately retained and still block deletion of that program.
    """
    campaign_schema_ready(db)
    can_manage(staff)
    promotion=owned_campaign(db,staff,promotion_id)
    if promotion.status!='archived':
        raise HTTPException(409,'Archive the campaign before permanently deleting it.')

    # Keep the monthly quota event, but detach it from the deleted creative.
    # This preserves the allowance count without a foreign-key reference.
    from .models_v0727 import CampaignWidgetUsage
    usage_rows=db.scalars(select(CampaignWidgetUsage).where(
        CampaignWidgetUsage.promotion_id==promotion.id,
    ).with_for_update()).all()
    for usage in usage_rows:
        if usage.merchant_id!=staff.merchant_id:
            raise HTTPException(409,'Campaign usage ownership mismatch; deletion was stopped.')
        usage.promotion_id=None
    db.flush()

    # Remove the gallery FK row and detach durable media registry records. The
    # external objects are left for the existing age-gated orphan cleanup job.
    from .campaign_gallery_v0624 import CampaignGallery, gallery_ready
    if gallery_ready(db):
        gallery=db.get(CampaignGallery,promotion.id)
        if gallery:
            if gallery.merchant_id!=staff.merchant_id:
                raise HTTPException(409,'Campaign gallery ownership mismatch; deletion was stopped.')
            db.delete(gallery)
    from .media_assets_v0725 import CampaignMediaAsset, media_registry_ready
    if media_registry_ready(db):
        assets=db.scalars(select(CampaignMediaAsset).where(
            CampaignMediaAsset.promotion_id==promotion.id,
        ).with_for_update()).all()
        for asset in assets:
            if asset.merchant_id!=staff.merchant_id:
                raise HTTPException(409,'Campaign media ownership mismatch; deletion was stopped.')
            asset.promotion_id=None
    from .management_v0624 import audit
    audit(db,staff,'campaign',promotion.id,'delete')
    db.delete(promotion)
    db.commit()
    return {'deleted':True,'id':promotion_id,'customer_history_retained':True}


_empty_home_logged_at = float('-inf')


def promotion_visibility_summary(db, now, rows):
    """Private, read-only aggregate diagnostics; do not disclose merchant records."""
    current = and_(*promotion_time_filters(now))
    program_ok = and_(current, Program.status=='published')
    merchant_ok = and_(program_ok, Merchant.status=='active',
                       Program.merchant_id==Merchant.id)
    location_ok = and_(merchant_ok, Store.active.is_(True),
                        Store.merchant_id==Merchant.id)
    counts=db.execute(select(
        func.count(Promotion.id),
        func.count(Promotion.id).filter(Promotion.status=='published'),
        func.count(Promotion.id).filter(current),
        func.count(Promotion.id).filter(program_ok),
        func.count(Promotion.id).filter(merchant_ok),
        func.count(Promotion.id).filter(location_ok)
    ).select_from(Promotion)
     .outerjoin(Program,Promotion.program_id==Program.id)
     .outerjoin(Merchant,Promotion.merchant_id==Merchant.id)
     .outerjoin(Store,Program.store_id==Store.id)).one()
    result=dict(zip(('total','published','current','program_published',
                     'merchant_active','location_active'),counts))
    from .pilot_readiness_v069 import acquisition_gate_enabled, merchant_receipt_report
    reasons=Counter()
    seen=set()
    if acquisition_gate_enabled():
        for p in rows:
            key=(p.merchant_id,p.program_id)
            if key in seen:continue
            seen.add(key)
            report=merchant_receipt_report(db,*key)
            reasons.update(report.get('blocked_by',[]))
            if len(seen)>=100:break
    result.update(readiness_blockers=dict(reasons), inspected_programs=len(seen))
    return result


@router.get('/v1/promotions')
def public_promotions(limit:int=Query(12,ge=1,le=30),db:Session=Depends(get_db),
                      surface:Literal['default','home']='default'):
    campaign_schema_ready(db)
    # Temporary display-only exception. Re-enable strict Home gating with
    # PRUVS_HOME_WIDGET_LOCATION_CHECK_ENABLED=true; no migration is needed.
    home_bypass = (surface == 'home' and
        os.getenv('PRUVS_HOME_WIDGET_LOCATION_CHECK_ENABLED', 'true').strip().lower() == 'false')
    location_filters = () if home_bypass else (Store.active.is_(True),)
    # Filter *before* limiting. A backlog of paused/expired rows must not
    # crowd live campaigns out of the customer's feed.
    now=utcnow()
    rows=db.scalars(
        select(Promotion)
        .join(Program,Promotion.program_id==Program.id)
        .join(Merchant,Promotion.merchant_id==Merchant.id)
        .join(Store,Program.store_id==Store.id)
        .where(*promotion_time_filters(now),
               Program.status=='published',
               Program.merchant_id==Merchant.id,
               Merchant.status=='active',
               Store.merchant_id==Merchant.id,*location_filters)
        .order_by(Promotion.published_at.desc(),Promotion.id.desc())
    ).all()
    from .pilot_readiness_v069 import merchant_acquisition_ready, widget_location_bypass_allowed
    result=[]; eligibility={}
    for p in rows:
        key=(p.merchant_id,p.program_id)
        if key not in eligibility:
            ready=merchant_acquisition_ready(db,p.merchant_id,p.program_id)
            display=home_bypass and (ready or widget_location_bypass_allowed(db,p.merchant_id,p.program_id))
            eligibility[key]=(ready,display)
        ready,display=eligibility[key]
        if home_bypass and display:
            # Keep genuine receipt and live flags, even for display-only widgets.
            program=db.get(Program,p.program_id)
            store=db.get(Store,program.store_id)
            receipt_ready=bool(ready and store and store.active)
            creative=promo_json(p,db,now=now,acquisition_ready=receipt_ready)
            creative['widget_visible']=True
            result.append(creative)
        elif ready:
            result.append(promo_json(p,db,now=now,acquisition_ready=True))
        if len(result)>=limit:break
    if surface=='home' and not result:
        global _empty_home_logged_at
        tick=time.monotonic()
        if tick-_empty_home_logged_at>=60:
            _empty_home_logged_at=tick
            try:
                logging.getLogger(__name__).warning('Home campaign feed empty: %s',
                    promotion_visibility_summary(db,now,rows))
            except Exception:
                logging.getLogger(__name__).warning('Home campaign visibility diagnostic unavailable')
    return result

class IssuePurchaseIn(BaseModel):
    program_id: str
    amount_minor: int=Field(ge=1,le=10000000)

class CodeIn(BaseModel):
    program_id: str
    code: str=Field(min_length=24,max_length=24,pattern=r'^[A-Fa-f0-9]{24}$')

class ClaimIn(CodeIn):
    receipt_proof: str=Field(min_length=60,max_length=4096)

def purchase_for_code(db,payload):
    code_hash=hashlib.sha256(payload.code.upper().encode('ascii')).hexdigest()
    return db.scalar(select(PurchaseCode).where(PurchaseCode.code_hash==code_hash).with_for_update())

def validate_purchase(row,program_id):
    if not row or row.program_id!=program_id or row.claim_id is not None or aware(row.expires_at)<=utcnow():
        raise HTTPException(404,'Purchase code invalid, expired or already used.')

@router.post('/v1/merchant/pilot/purchases/issue',status_code=201)
def issue_purchase(payload:IssuePurchaseIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    pilot_enabled();can_manage(staff)
    p=owned_program(db,staff,payload.program_id)
    if p.status!='published':raise HTTPException(409,'Program must be published')
    from .pilot_enrollment_v0612 import db_mode_enabled, program_pilot_allowed
    if db_mode_enabled() and not program_pilot_allowed(db,p):
        raise HTTPException(403,'This loyalty program and location are not approved for receipt rewards')
    if payload.amount_minor<p.min_purchase_minor:raise HTTPException(422,'Purchase below loyalty minimum')
    store=db.get(Store,p.store_id)
    if not store or not store.active:raise HTTPException(409,'Store inactive')
    # 96-bit unpredictable code, never persisted in plaintext; issue ONLY after completed checkout.
    code=secrets.token_hex(12).upper()
    row=PurchaseCode(merchant_id=staff.merchant_id,program_id=p.id,
                     code_hash=hashlib.sha256(code.encode()).hexdigest(),
                     amount_minor=payload.amount_minor,expires_at=utcnow()+timedelta(minutes=30))
    db.add(row);db.commit()
    return {'purchase_code':code,'expires_at':row.expires_at.isoformat(),
            'amount_minor':row.amount_minor,'currency':p.currency,
            'message':'Give this one-use code to the customer after the completed sale.'}

@router.post('/v1/merchant/pilot/purchases/amount')
def lookup_purchase_amount(payload:CodeIn,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    """Return the stored completed-sale amount for this merchant's code, including historical claims."""
    pilot_enabled();can_manage(staff)
    program=owned_program(db,staff,payload.program_id)
    digest=hashlib.sha256(payload.code.upper().encode('ascii')).hexdigest()
    row=db.scalar(select(PurchaseCode).where(
        PurchaseCode.code_hash==digest,
        PurchaseCode.merchant_id==staff.merchant_id,
        PurchaseCode.program_id==program.id))
    if not row:raise HTTPException(404,'Purchase code was not found for this loyalty program.')
    return {'program_id':program.id,'amount_minor':row.amount_minor,'currency':program.currency}

@router.post('/v1/customer/pilot/purchases/preview')
def preview_purchase(payload:CodeIn,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    pilot_enabled()
    p=db.get(Program,payload.program_id)
    if not p or p.status!='published' or not campaign_accepts_new_activity(db,p):raise HTTPException(404,'Program unavailable')
    from .pilot_enrollment_v0612 import db_mode_enabled, program_pilot_allowed
    if db_mode_enabled() and not program_pilot_allowed(db,p):
        raise HTTPException(403,'This loyalty program and location are not approved for receipt rewards')
    member=db.scalar(select(Membership).where(Membership.program_id==p.id,Membership.consumer_id==consumer_id))
    if not member:raise HTTPException(403,'Join the program before claiming')
    row=purchase_for_code(db,payload);validate_purchase(row,p.id)
    store=db.get(Store,p.store_id)
    return {'store_id':p.store_id,'store_name':store.name if store else '',
            'amount_minor':row.amount_minor,'currency':p.currency}

@router.post('/v1/customer/pilot/claims',status_code=201)
def claim_purchase(payload:ClaimIn,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    pilot_enabled()
    if os.getenv('PRUVS_BUSINESS_V06_REQUIRE_EVIDENCE','false').lower()=='true':
        raise HTTPException(409,'Use the updated v0.6 receipt submission flow.')
    p=db.get(Program,payload.program_id)
    if not p or p.status!='published' or not campaign_accepts_new_activity(db,p):raise HTTPException(404,'Program unavailable')
    from .pilot_enrollment_v0612 import db_mode_enabled, program_pilot_allowed
    if db_mode_enabled() and not program_pilot_allowed(db,p):
        raise HTTPException(403,'This loyalty program and location are not approved for receipt rewards')
    member=db.scalar(select(Membership).where(Membership.program_id==p.id,Membership.consumer_id==consumer_id))
    if not member:raise HTTPException(403,'Join the program first')
    row=purchase_for_code(db,payload);validate_purchase(row,p.id)
    proof=decode(payload.receipt_proof,get_settings().pruvs_bridge_secret,'pruvs-core','pruvs-business','receipt_proof')
    if proof.get('sub')!=consumer_id or proof.get('store_id')!=p.store_id or proof.get('currency')!=p.currency:
        raise HTTPException(403,'Receipt verification mismatch')
    amt=proof.get('amount_minor')
    if type(amt) is not int or amt!=row.amount_minor or amt<p.min_purchase_minor:
        raise HTTPException(422,'Receipt amount does not match verified purchase code')
    rid=proof.get('receipt_id')
    if not isinstance(rid,str) or not re.fullmatch('[a-f0-9]{64}',rid):
        raise HTTPException(422,'Invalid receipt reference')
    c=ReceiptClaim(merchant_id=p.merchant_id,program_id=p.id,consumer_id=consumer_id,
                   external_receipt_id=rid,amount_minor=amt,source_system='pruvs',status='pending')
    try:
        db.add(c);db.flush();row.claim_id=c.id
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Receipt or purchase code already used') from None
    return {'claim_id':c.id,'status':'pending',
            'message':'Merchant approval required. No stamps have been credited.'}
