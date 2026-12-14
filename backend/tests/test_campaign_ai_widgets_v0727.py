"""Per-user creative profiles and merchant-shared campaign-widget limits."""
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session

from business.db import Base
from business.models import Merchant, Staff
from business.models_v0727 import CampaignAIEdit, CampaignAIProfile, CampaignWidgetUsage
from business.campaign_ai_profiles_v0727 import (
    DEFAULT_CAMPAIGN_SCRIPT,
    MONTHLY_WIDGET_LIMIT,
    campaign_quota_json,
    current_month_key,
    effective_script,
    recent_copy_edits,
    record_copy_edit,
    require_widget_quota,
)


@pytest.fixture
def campaign_db():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        merchant = Merchant(name='Campaign Test Merchant', status='active')
        db.add(merchant)
        db.flush()
        owner = Staff(merchant_id=merchant.id, email='owner@example.test',
                      password_hash='test-hash', role='owner')
        manager = Staff(merchant_id=merchant.id, email='manager@example.test',
                        password_hash='test-hash', role='manager')
        db.add_all((owner, manager))
        db.commit()
        yield db, merchant, owner, manager
    engine.dispose()


def test_campaign_allowance_is_shared_by_all_merchant_users(campaign_db):
    db, merchant, owner, manager = campaign_db
    month = current_month_key()
    for index in range(MONTHLY_WIDGET_LIMIT):
        db.add(CampaignWidgetUsage(
            staff_id=owner.id if index < 2 else manager.id,
            merchant_id=merchant.id,
            promotion_id=f'promotion-{index}',
            month_key=month,
        ))
    db.commit()

    quota = campaign_quota_json(db, manager)
    assert quota['created'] == 3
    assert quota['remaining'] == 0
    assert quota['live_limit'] == 1
    with pytest.raises(HTTPException) as error:
        require_widget_quota(db, manager)
    assert error.value.status_code == 429
    assert error.value.detail['code'] == 'CAMPAIGN_MONTHLY_LIMIT_REACHED'
    assert error.value.detail['limit'] == MONTHLY_WIDGET_LIMIT


def test_ai_scripts_and_copy_edits_are_isolated_per_user(campaign_db):
    db, _, owner, manager = campaign_db
    assert effective_script(db, owner.id) == DEFAULT_CAMPAIGN_SCRIPT
    db.add(CampaignAIProfile(staff_id=owner.id, script='Use a calm, editorial cafe voice.'))
    db.commit()
    assert effective_script(db, owner.id) == 'Use a calm, editorial cafe voice.'
    assert effective_script(db, manager.id) == DEFAULT_CAMPAIGN_SCRIPT

    for index in range(13):
        record_copy_edit(db, owner.id, {
            'generated_headline': f'Generated headline {index}',
            'generated_message': f'Generated campaign message {index}.',
        }, f'Edited headline {index}', f'Edited campaign message {index}.')
    db.commit()

    edits = recent_copy_edits(db, owner.id)
    assert len(edits) == 5
    assert edits[-1]['edited_headline'].startswith('Edited headline')
    assert recent_copy_edits(db, manager.id) == []
    assert db.scalar(select(func.count(CampaignAIEdit.id)).where(
        CampaignAIEdit.staff_id == owner.id)) == 12


def test_month_key_uses_utc_calendar():
    assert current_month_key(datetime(2026, 12, 2, tzinfo=timezone.utc)) == '2026-12'
