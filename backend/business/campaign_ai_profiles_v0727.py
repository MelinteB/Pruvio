"""Per-user campaign AI direction, admin editing and revision learning."""
from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .db import get_db
from .models import Merchant, Promotion, Staff, utcnow
from .models_v0727 import CampaignAIEdit, CampaignAIProfile, CampaignWidgetUsage
from .security import merchant_actor
from .pilot_enrollment_v0612 import require_platform_admin

router = APIRouter(tags=['Campaign AI profiles'])

DEFAULT_CAMPAIGN_SCRIPT = (
    'Create warm, polished, concise local-business storytelling. Lead with the real '
    'location experience and visible product; give every photo a clear role in one '
    'coherent narrative; use a strong first-second hook, readable on-screen captions, '
    'natural transitions and a specific, low-pressure call to action. Keep the work '
    'authentic and mobile-first. Never invent menu items, ingredients, prices, dates, '
    'availability, merchant claims or loyalty terms. The published loyalty program '
    'and location supplied by Pruvs are authoritative.'
)
MONTHLY_WIDGET_LIMIT = 3


def monthly_widget_limit(db: Session, merchant_id: str) -> int:
    # Preserve the three-campaign Starter allowance and scale higher tiers by
    # their included loyalty program capacity.
    from .subscription_entitlements import paid_plan
    plan = paid_plan(db, merchant_id)
    return max(MONTHLY_WIDGET_LIMIT, int(plan.programs)) if plan else MONTHLY_WIDGET_LIMIT


def current_month_key(now=None) -> str:
    now = now or utcnow()
    return now.astimezone(timezone.utc).strftime('%Y-%m')


def monthly_widget_usage(db: Session, merchant_id: str) -> int:
    return int(db.scalar(select(func.count(CampaignWidgetUsage.id)).where(
        CampaignWidgetUsage.merchant_id == merchant_id,
        CampaignWidgetUsage.month_key == current_month_key(),
    )) or 0)


def campaign_quota_json(db: Session, staff: Staff) -> dict:
    now = utcnow().astimezone(timezone.utc)
    next_month = datetime(now.year + (1 if now.month == 12 else 0),
                          1 if now.month == 12 else now.month + 1, 1,
                          tzinfo=timezone.utc)
    used = monthly_widget_usage(db, staff.merchant_id)
    limit = monthly_widget_limit(db, staff.merchant_id)
    live = int(db.scalar(select(func.count(Promotion.id)).where(
        Promotion.merchant_id == staff.merchant_id,
        Promotion.status == 'published', Promotion.expires_at > now,
    )) or 0)
    return {'month': current_month_key(now), 'monthly_limit': limit,
            'created': used, 'remaining': max(0, limit - used),
            'live': live, 'live_limit': 1, 'resets_at': next_month.isoformat()}


def require_widget_quota(db: Session, staff: Staff) -> str:
    month_key = current_month_key()
    used = monthly_widget_usage(db, staff.merchant_id)
    limit = monthly_widget_limit(db, staff.merchant_id)
    if used >= limit:
        now = utcnow().astimezone(timezone.utc)
        next_month = datetime(now.year + (1 if now.month == 12 else 0),
                              1 if now.month == 12 else now.month + 1, 1,
                              tzinfo=timezone.utc)
        prompt = (f"You have used all {limit} campaign widgets for this month. "
                  f"Top up your campaign allowance or try again after {next_month:%d %b %Y}.")
        raise HTTPException(429, detail={
            'code': 'CAMPAIGN_MONTHLY_LIMIT_REACHED',
            'message': prompt,
            'top_up_prompt': prompt,
            'used': used, 'limit': limit,
            'resets_at': next_month.isoformat(),
        })
    return month_key


class ProfileUpdate(BaseModel):
    script: str = Field(max_length=4000)


def effective_script(db: Session, staff_id: str, language: str = 'en') -> str:
    profile = db.get(CampaignAIProfile, staff_id)
    custom = profile.script if profile else None
    import os
    if os.getenv('PRUVS_BUSINESS_ADMIN_V2_ENABLED', '').lower() == 'true':
        from .platform_admin_store import resolve_script
        return resolve_script(db, language, custom, DEFAULT_CAMPAIGN_SCRIPT)
    return custom.strip() if custom and custom.strip() else DEFAULT_CAMPAIGN_SCRIPT


def recent_copy_edits(db: Session, staff_id: str, limit: int = 5) -> list[dict]:
    rows = db.scalars(select(CampaignAIEdit).where(
        CampaignAIEdit.staff_id == staff_id
    ).order_by(CampaignAIEdit.created_at.desc()).limit(limit)).all()
    return [{
        'generated_headline': row.generated_headline,
        'edited_headline': row.edited_headline,
        'generated_message': row.generated_message,
        'edited_message': row.edited_message,
    } for row in reversed(rows)]


def record_copy_edit(db: Session, staff_id: str, source: dict | None,
                     final_headline: str, final_message: str) -> None:
    if not source:
        return
    if hasattr(source, 'model_dump'):
        source = source.model_dump()
    generated_headline = str(source.get('generated_headline') or '').strip()[:100]
    generated_message = str(source.get('generated_message') or '').strip()[:500]
    final_headline = final_headline.strip()[:100]
    final_message = final_message.strip()[:500]
    if not generated_headline or not generated_message:
        return
    if generated_headline == final_headline and generated_message == final_message:
        return
    db.add(CampaignAIEdit(
        staff_id=staff_id,
        generated_headline=generated_headline,
        edited_headline=final_headline,
        generated_message=generated_message,
        edited_message=final_message,
    ))
    db.flush()
    older = db.scalars(select(CampaignAIEdit).where(
        CampaignAIEdit.staff_id == staff_id
    ).order_by(CampaignAIEdit.created_at.desc()).offset(12)).all()
    for row in older:
        db.delete(row)


@router.get('/v1/platform/campaign-ai-profiles')
def list_campaign_ai_profiles(staff: Staff = Depends(require_platform_admin),
                              db: Session = Depends(get_db)):
    rows = db.execute(select(Staff, Merchant).join(
        Merchant, Merchant.id == Staff.merchant_id
    ).where(Staff.role.in_(('owner', 'manager'))).order_by(
        Merchant.name, Staff.email)).all()
    profiles = {row.staff_id: row for row in db.scalars(
        select(CampaignAIProfile)).all()}
    return [{
        'staff_id': member.id,
        'email': member.email,
        'role': member.role,
        'active': member.active,
        'merchant_id': merchant.id,
        'merchant_name': merchant.name,
        'script': (profiles[member.id].script if member.id in profiles
                   else DEFAULT_CAMPAIGN_SCRIPT),
        'customized': bool(member.id in profiles and profiles[member.id].script.strip()),
        'updated_at': (profiles[member.id].updated_at.isoformat()
                       if member.id in profiles else None),
    } for member, merchant in rows]


@router.put('/v1/platform/campaign-ai-profiles/{staff_id}')
def update_campaign_ai_profile(staff_id: str, payload: ProfileUpdate,
                               admin: Staff = Depends(require_platform_admin),
                               db: Session = Depends(get_db)):
    member = db.get(Staff, staff_id)
    if not member or member.role not in ('owner', 'manager'):
        raise HTTPException(404, 'Merchant campaign user not found.')
    script = payload.script.strip()
    profile = db.get(CampaignAIProfile, staff_id)
    if profile is None:
        profile = CampaignAIProfile(staff_id=staff_id, script=script,
                                    updated_by_staff_id=admin.id)
        db.add(profile)
    else:
        profile.script = script
        profile.updated_by_staff_id = admin.id
        profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {'staff_id': staff_id, 'script': script or DEFAULT_CAMPAIGN_SCRIPT,
            'customized': bool(script), 'updated_at': profile.updated_at.isoformat()}


@router.get('/v1/merchant/promotions/ai-profile')
def merchant_campaign_ai_profile(staff: Staff = Depends(merchant_actor),
                                 db: Session = Depends(get_db)):
    profile = db.get(CampaignAIProfile, staff.id)
    return {'script': effective_script(db, staff.id),
            'customized': bool(profile and profile.script.strip()),
            'updated_at': profile.updated_at.isoformat() if profile else None}
