import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from business.db import Base
from business.models import Merchant, Staff
from business.merchant_enrollment import MerchantSignup, MerchantLegalProfile, UTC
from business.management_v0624 import ArchivedLocation, ManagementAudit
from business.merchant_reviews import MerchantDecision, decide_merchant_review, list_merchant_reviews


@pytest.fixture
def review_db():
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        Merchant.__table__, Staff.__table__, MerchantSignup.__table__,
        MerchantLegalProfile.__table__, ArchivedLocation.__table__, ManagementAudit.__table__,
    ])
    with Session(engine, expire_on_commit=False) as db:
        ops = Merchant(id="ops", name="Operations", status="active")
        merchant = Merchant(id="merchant", name="Example", status="pending")
        admin = Staff(id="admin", merchant_id="ops", email="admin@example.invalid",
                      password_hash="hash", role="platform_admin", active=True)
        owner = Staff(id="owner", merchant_id="merchant", email="owner@example.invalid",
                      password_hash="hash", role="owner", active=False)
        signup = MerchantSignup(id="signup", owner_email=owner.email,
                                owner_password_hash="hash", session_hash="session",
                                profile={"legal_name": "Example SRL"}, status="pending_review",
                                merchant_id="merchant", email_verified_at=UTC())
        legal = MerchantLegalProfile(id="legal", merchant_id="merchant",
                                     profile={"legal_name": "Example SRL", "tax_id": "123456"},
                                     review_status="pending_review")
        db.add_all((ops, merchant, admin, owner, signup, legal))
        db.commit()
        yield db, admin, merchant, owner, signup, legal
    engine.dispose()


def test_approval_activates_only_verified_pending_owner_and_audits(review_db):
    db, admin, merchant, owner, signup, legal = review_db
    rows = list_merchant_reviews(admin=admin, db=db)
    assert len(rows) == 1
    assert rows[0]["details"]["tax_id"] == "123456"
    assert "owner_password_hash" not in str(rows)
    result = decide_merchant_review("signup", MerchantDecision(action="approve", note="Reviewed"),
                                    admin=admin, db=db)
    assert result["status"] == "approved"
    assert merchant.status == "active" and owner.active is True
    assert legal.review_status == "approved"
    audits = db.scalars(select(ManagementAudit)).all()
    assert len(audits) == 1 and audits[0].actor_id == admin.id
    with pytest.raises(HTTPException) as repeat:
        decide_merchant_review("signup", MerchantDecision(action="approve"), admin=admin, db=db)
    assert repeat.value.status_code == 409


def test_rejection_requires_reason_and_keeps_owner_inactive(review_db):
    db, admin, merchant, owner, signup, legal = review_db
    with pytest.raises(HTTPException) as missing:
        decide_merchant_review("signup", MerchantDecision(action="reject"), admin=admin, db=db)
    assert missing.value.status_code == 422
    result = decide_merchant_review("signup", MerchantDecision(action="reject", note="Incorrect registry"),
                                    admin=admin, db=db)
    assert result["status"] == "rejected"
    assert merchant.status == "rejected" and owner.active is False


def test_pending_owner_cannot_approve_their_own_merchant(review_db):
    db, admin, merchant, owner, signup, legal = review_db
    admin.merchant_id = merchant.id
    with pytest.raises(HTTPException) as own:
        decide_merchant_review("signup", MerchantDecision(action="approve"), admin=admin, db=db)
    assert own.value.status_code == 403
    assert merchant.status == "pending" and owner.active is False


def test_unverified_signup_cannot_be_approved(review_db):
    db, admin, merchant, owner, signup, legal = review_db
    signup.email_verified_at = None
    with pytest.raises(HTTPException) as unverified:
        decide_merchant_review("signup", MerchantDecision(action="approve"), admin=admin, db=db)
    assert unverified.value.status_code == 409
    assert merchant.status == "pending" and owner.active is False


def test_merchant_owner_cannot_call_platform_review(review_db):
    db, admin, merchant, owner, signup, legal = review_db
    with pytest.raises(HTTPException) as forbidden:
        list_merchant_reviews(admin=owner, db=db)
    assert forbidden.value.status_code == 403
