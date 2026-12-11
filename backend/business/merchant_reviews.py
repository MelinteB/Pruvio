"""Platform administrator review of verified merchant registrations.

A merchant owner cannot approve their own business. Decisions are atomic and
audited; only an approved merchant with an activated owner can sign in.
"""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .merchant_enrollment import MerchantSignup, MerchantLegalProfile, UTC
from .models import Merchant, Staff
from .management_v0624 import ManagementAudit, require_management
from .pilot_enrollment_v0612 import require_platform_admin

router = APIRouter(prefix="/v1/platform/merchant-reviews", tags=["Merchant account approval"])
LEGAL_FIELDS = (
    "legal_name", "trade_name", "tax_id", "registry_number", "caen_code",
    "registered_address", "city", "county", "postal_code", "country",
    "business_email", "business_phone", "owner_full_name", "owner_email",
    "first_location_name", "terms_version", "terms_accepted_at",
    "privacy_version", "privacy_acknowledged_at",
)


class MerchantDecision(BaseModel):
    action: Literal["approve", "reject"]
    note: str = Field(default="", max_length=500)


def review_json(signup, merchant, legal):
    profile = legal.profile if isinstance(legal.profile, dict) else {}
    return {
        "signup_id": signup.id, "merchant_id": merchant.id,
        "merchant_name": merchant.name, "status": signup.status,
        "merchant_status": merchant.status, "review_status": legal.review_status,
        "email_verified": signup.email_verified_at is not None,
        "created_at": signup.created_at.isoformat() if signup.created_at else None,
        "reviewed_at": legal.approved_at.isoformat() if legal.approved_at else None,
        "details": {key: profile.get(key) for key in LEGAL_FIELDS},
    }


@router.get("")
def list_merchant_reviews(
    status: Literal["pending_review", "approved", "rejected", "all"] = "pending_review",
    admin: Staff = Depends(require_platform_admin), db: Session = Depends(get_db),
):
    require_platform_admin(admin)
    query = (select(MerchantSignup, Merchant, MerchantLegalProfile)
             .join(Merchant, Merchant.id == MerchantSignup.merchant_id)
             .join(MerchantLegalProfile, MerchantLegalProfile.merchant_id == Merchant.id)
             .where(MerchantSignup.email_verified_at.is_not(None))
             .order_by(MerchantSignup.created_at.desc()).limit(100))
    if status != "all":
        query = query.where(MerchantSignup.status == status)
    return [review_json(signup, merchant, legal) for signup, merchant, legal in db.execute(query).all()]


@router.post("/{signup_id}/decision")
def decide_merchant_review(
    signup_id: str, decision: MerchantDecision,
    admin: Staff = Depends(require_platform_admin), db: Session = Depends(get_db),
):
    require_platform_admin(admin)
    require_management(db)
    if decision.action == "reject" and not decision.note.strip():
        raise HTTPException(422, "A rejection reason is required.")
    signup = db.scalar(select(MerchantSignup).where(MerchantSignup.id == signup_id).with_for_update())
    if not signup:
        raise HTTPException(404, "Merchant application not found.")
    if signup.status != "pending_review" or not signup.email_verified_at or not signup.merchant_id:
        raise HTTPException(409, "This verified application is no longer pending review.")
    merchant = db.scalar(select(Merchant).where(Merchant.id == signup.merchant_id).with_for_update())
    legal = db.scalar(select(MerchantLegalProfile).where(
        MerchantLegalProfile.merchant_id == signup.merchant_id).with_for_update())
    owner = db.scalar(select(Staff).where(
        Staff.merchant_id == signup.merchant_id, Staff.role == "owner").with_for_update())
    if (not merchant or not legal or not owner or merchant.status != "pending"
            or legal.review_status != "pending_review" or owner.active
            or owner.email.lower() != signup.owner_email.lower()):
        raise HTTPException(409, "Merchant application state changed; refresh the review.")
    if admin.merchant_id == merchant.id:
        raise HTTPException(403, "An administrator cannot review their own merchant.")
    now = UTC()
    target = "approved" if decision.action == "approve" else "rejected"
    signup.status = target
    legal.review_status = target
    legal.approved_at = now if target == "approved" else None
    merchant.status = "active" if target == "approved" else "rejected"
    if target == "approved":
        owner.active = True
    db.add(ManagementAudit(
        merchant_id=merchant.id, actor_id=admin.id, object_type="merchant",
        object_id=merchant.id, action="approve" if target == "approved" else "reject",
        details=json.dumps({
            "signup_id": signup.id, "old_status": "pending_review",
            "new_status": target, "note": decision.note.strip(),
        }, ensure_ascii=False),
    ))
    db.commit()
    return review_json(signup, merchant, legal)
