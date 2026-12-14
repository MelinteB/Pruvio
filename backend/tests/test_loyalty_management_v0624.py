"""Focused checks for Release 02 readiness and campaign rules."""
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from business import pilot_readiness_v069 as readiness
from business import pilot_v05 as pilot
from business.campaign_skills_v0624 import CAMPAIGN_SKILLS
from business.ai_campaign_v067 import CampaignBrief

def test_readiness_requires_all_flags_and_schema():
    checks={'campaign_media':True,'customer_codes':True,'discount_reconciliation':True,
            'program_scoped_pilot_approval':True}
    kwargs=dict(receipts_enabled=True,codes_enabled=True,merchant_allowed=True,evidence_required=True)
    assert readiness.summarize_readiness(checks,**kwargs)['receipt_review_ready']
    for key in kwargs:
        report=readiness.summarize_readiness(checks,**{**kwargs,key:False})
        assert not report['receipt_review_ready']
        assert report['blocked_by']

def test_acquisition_gate_fails_closed(monkeypatch):
    monkeypatch.setattr(readiness,'acquisition_gate_enabled',lambda:True)
    monkeypatch.setattr(readiness,'merchant_receipt_report',lambda db,mid,pid=None:{'receipt_review_ready':False})
    assert not readiness.merchant_acquisition_ready(None,'merchant')
    monkeypatch.setattr(readiness,'merchant_receipt_report',lambda db,mid,pid=None:{'receipt_review_ready':True})
    assert readiness.merchant_acquisition_ready(None,'merchant')

def test_publish_requires_activation(monkeypatch):
    p=SimpleNamespace(id='p',merchant_id='m',store_id='s',status='published')
    staff=SimpleNamespace(merchant_id='m')
    merchant=SimpleNamespace(id='m',status='active')
    store=SimpleNamespace(merchant_id='m',active=True)
    db=SimpleNamespace(get=lambda cls,key:merchant if key=='m' else store)
    monkeypatch.setattr(pilot,'can_reopen_program',lambda *a:p)
    monkeypatch.setattr(readiness,'acquisition_gate_enabled',lambda:True)
    monkeypatch.setattr(readiness,'merchant_receipt_report',lambda *a:{'receipt_review_ready':False})
    with pytest.raises(HTTPException) as exc:
        pilot.require_publishable_campaign(db,staff,None)
    assert exc.value.status_code==409
    monkeypatch.setattr(readiness,'merchant_receipt_report',lambda *a:{'receipt_review_ready':True})
    pilot.require_publishable_campaign(db,staff,None)

def test_skills_have_bilingual_versioned_direction():
    assert len(CAMPAIGN_SKILLS)==9
    for skill in CAMPAIGN_SKILLS.values():
        assert skill['version']==1
        assert set(skill['direction'])=={'en','ro'}
        assert all(skill['direction'].values())
    assert CampaignBrief(program_id='x'*36,goal='Return for more').skill_id=='loyalty'

import os
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from business import main as business_main
from business.db import Base
from business.models import Merchant, Store, Staff, Program, Membership, Promotion, ReceiptClaim, Reward
from business.models_v0612 import MerchantPilotEnrollment
from business.models_v0726 import ProgramPilotEnrollment
from business import campaign_gallery_v0624 as galleries
from business import management_v0624 as management
from business.subscription_entitlements import usage_counts
from business.ai_campaign_v067 import campaign_provider_input

@pytest.fixture
def lifecycle_db(monkeypatch):
    url=os.getenv('PRUVS_TEST_DATABASE_URL','sqlite://')
    # Only a dedicated CI database may be used for destructive test setup.
    if url!='sqlite://' and not url.startswith('postgresql+psycopg://pruvs_test:'):
        raise RuntimeError('Refusing non-test database')
    engine=create_engine(url)
    Base.metadata.create_all(engine)
    try:
        with Session(engine,expire_on_commit=False) as db:
            merchant=Merchant(name='Release 02 test');db.add(merchant);db.flush()
            staff=Staff(merchant_id=merchant.id,email='owner@example.test',password_hash='test',role='owner')
            store=Store(merchant_id=merchant.id,name='Test cafe',latitude=44.4,longitude=26.1)
            db.add_all([staff,store]);db.flush()
            program=Program(merchant_id=merchant.id,store_id=store.id,title='Visit rewards',stamps_required=5,reward_minor=2000,status='published')
            db.add(program);db.commit()
            yield db,merchant,staff,store,program
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()

def test_actual_discovery_and_join_require_all_activation_controls(lifecycle_db,monkeypatch):
    db,m,staff,store,p=lifecycle_db
    for flag in ('PRUVS_BUSINESS_PILOT_DB_ENROLLMENT_ENABLED','PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED','PRUVS_BUSINESS_CUSTOMER_CODES_V12_ENABLED','PRUVS_BUSINESS_V06_REQUIRE_EVIDENCE'):
        monkeypatch.setenv(flag,'true')
    assert business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)==[]
    with pytest.raises(HTTPException):
        business_main.join_program(p.id,consumer_id='customer-a',db=db)
    enrollment=ProgramPilotEnrollment(program_id=p.id,merchant_id=m.id,store_id=store.id,status='approved')
    db.add(enrollment);db.commit()
    assert readiness.merchant_receipt_report(db,m.id,p.id)['receipt_review_ready']
    assert business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)[0]['program']['id']==p.id
    result=business_main.join_program(p.id,consumer_id='customer-a',db=db)
    assert result['membership_id']
    enrollment.status='revoked';db.commit()
    assert business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)==[]
    assert db.scalar(select(Membership).where(Membership.program_id==p.id))

def test_archive_protects_existing_customer_progress(lifecycle_db):
    db,m,staff,store,p=lifecycle_db
    p.status='paused';db.add(Membership(program_id=p.id,consumer_id='customer-a',stamps=1));db.commit()
    with pytest.raises(HTTPException) as e:
        business_main.archive_location(store.id,staff=staff,db=db)
    assert e.value.status_code==409
    assert store.active
    assert db.scalar(select(Membership).where(Membership.program_id==p.id)).stamps==1


def test_delete_archived_program_preserves_completed_claims_and_rewards(lifecycle_db):
    db, merchant, staff, store, program = lifecycle_db
    program.status = 'archived'
    store.active = False
    claim = ReceiptClaim(merchant_id=merchant.id, program_id=program.id, consumer_id='customer',
                         external_receipt_id='old-receipt', amount_minor=3000, status='rejected')
    reward = Reward(merchant_id=merchant.id, program_id=program.id, consumer_id='customer',
                    status='redeemed')
    db.add_all([claim, reward])
    db.commit()
    assert management.program_counts(db, program)['pending_claims'] == 0
    assert management.program_counts(db, program)['outstanding_rewards'] == 0

    program_id = program.id
    result = business_main.delete_program(program_id, staff=staff, db=db)
    assert result == {'deleted': True, 'program_id': program_id, 'history_retained': True}
    assert business_main.get_programs(staff=staff, db=db) == []
    assert usage_counts(db, merchant.id)['programs'] == 0
    assert db.get(ReceiptClaim, claim.id).program_id == program_id
    assert db.get(Reward, reward.id).program_id == program_id
    assert business_main.delete_program(program_id, staff=staff, db=db) == result
    with pytest.raises(HTTPException) as exc:
        business_main.restore_program(program_id, staff=staff, db=db)
    assert exc.value.status_code == 404


def test_delete_archived_program_keeps_legacy_references(lifecycle_db):
    db, merchant, staff, store, program = lifecycle_db
    if db.bind.dialect.name == 'sqlite':
        db.execute(text('PRAGMA foreign_keys=ON'))
    db.execute(text('CREATE TABLE legacy_program_refs_delete_test ('
                    'program_id VARCHAR(36) NOT NULL REFERENCES loyalty_programs(id))'))
    try:
        program.status = 'archived'
        enrollment = ProgramPilotEnrollment(program_id=program.id, merchant_id=merchant.id,
                                            store_id=store.id, status='approved')
        db.add(enrollment)
        db.execute(text('INSERT INTO legacy_program_refs_delete_test VALUES (:program_id)'),
                   {'program_id': program.id})
        db.commit()

        result = business_main.delete_program(program.id, staff=staff, db=db)
        assert result['history_retained'] is True
        assert business_main.get_programs(staff=staff, db=db) == []
        assert db.get(ProgramPilotEnrollment, program.id) is not None
        assert db.scalar(text('SELECT program_id FROM legacy_program_refs_delete_test')) == program.id
    finally:
        db.rollback()
        db.execute(text('DROP TABLE IF EXISTS legacy_program_refs_delete_test'))
        db.commit()


def test_delete_archived_program_purges_only_an_unused_program(lifecycle_db):
    db, merchant, staff, store, program = lifecycle_db
    program.status = 'archived'
    claim = ReceiptClaim(merchant_id=merchant.id, program_id=program.id, consumer_id='customer',
                         external_receipt_id='pending-receipt', amount_minor=3000, status='pending')
    db.add(claim)
    db.commit()
    with pytest.raises(HTTPException) as exc:
        business_main.delete_program(program.id, staff=staff, db=db)
    assert exc.value.status_code == 409
    assert db.get(ReceiptClaim, claim.id) is not None

    db.delete(claim)
    db.commit()
    result = business_main.delete_program(program.id, staff=staff, db=db)
    assert result['history_retained'] is False
    assert db.get(Program, program.id) is None

def test_duplicate_program_is_idempotent_and_audited(lifecycle_db):
    db,m,staff,store,p=lifecycle_db
    first=business_main.duplicate_program(p.id,staff=staff,db=db)
    second=business_main.duplicate_program(p.id,staff=staff,db=db)
    assert first['id']==second['id'] and first['status']=='draft'
    assert db.scalar(select(management.ManagementAudit).where(management.ManagementAudit.object_id==first['id'])).action=='duplicate'

def test_only_one_published_loyalty_program_per_location(lifecycle_db):
    db,m,staff,store,existing=lifecycle_db
    second=Program(merchant_id=m.id,store_id=store.id,title='Lunch visits',stamps_required=4,
                   reward_minor=1500,status='draft')
    db.add(second);db.commit()
    with pytest.raises(HTTPException) as err:
        business_main.publish_program(second.id,staff=staff,db=db)
    assert err.value.status_code==409
    assert err.value.detail['code']=='ACTIVE_PROGRAM_EXISTS'
    assert err.value.detail['active_program_id']==existing.id
    assert second.status=='draft'

    existing.status='paused';db.commit()
    assert business_main.publish_program(second.id,staff=staff,db=db)['status']=='published'
    with pytest.raises(HTTPException) as err:
        business_main.resume_program(existing.id,staff=staff,db=db)
    assert err.value.status_code==409
    assert existing.status=='paused'

def test_gallery_roundtrip_order_and_cross_tenant_rejection(lifecycle_db,monkeypatch):
    db,m,staff,store,p=lifecycle_db
    promo=Promotion(merchant_id=m.id,program_id=p.id,headline='Coffee reward',message='Enjoy another visit.')
    db.add(promo);db.flush()
    keys=['campaigns/'+m.id+'/'+('a'*32)+'.jpg','campaigns/'+m.id+'/'+('b'*32)+'.jpg']
    monkeypatch.setattr(galleries,'bucket_config',lambda:{'PRUVS_CAMPAIGN_MEDIA_PUBLIC_BASE_URL':'https://media.example.test'})
    def read(staff,key):
        if not key.startswith('campaigns/'+staff.merchant_id+'/'):
            raise HTTPException(403,'Other merchant')
        return b'normalized-photo'
    monkeypatch.setattr(galleries,'read_merchant_campaign_source',read)
    assets=galleries.validate_gallery(db,staff,keys,'Coffee')
    galleries.save_gallery(db,promo,assets);db.commit()
    assert [x['media_key'] for x in galleries.gallery_assets(db,promo)]==keys
    galleries.save_gallery(db,promo,list(reversed(assets)));db.commit()
    assert [x['media_key'] for x in galleries.gallery_assets(db,promo)]==list(reversed(keys))
    with pytest.raises(HTTPException):
        galleries.validate_gallery(db,staff,['campaigns/other/'+'c'*32+'.jpg'],'Coffee')
    with pytest.raises(HTTPException):
        galleries.validate_gallery(db,staff,[keys[0],keys[0]],'Coffee')

def test_multi_photo_ai_context_keeps_all_images():
    result=campaign_provider_input({'program':'test'},[b'photo-one',b'photo-two'])
    assert len(result[0]['content'])==3
    assert all(row['type']=='input_image' for row in result[0]['content'][1:])

def test_numerical_conditions_are_not_repeated_in_advertising_copy():
    from business.campaign_copy_v0624 import validate_campaign_copy
    validate_campaign_copy('Coffee moments','Come back for another delicious visit.')
    for text in ('20 RON reward','5 qualifying receipts','5 cumpărături eligibile','30 lei minimum','20% discount'):
        with pytest.raises(ValueError):
            validate_campaign_copy('Coffee moments',text)


def test_expired_campaign_cannot_fall_back_to_discovery_or_join(lifecycle_db,monkeypatch):
    from datetime import timedelta
    from business.models import utcnow
    from business.campaign_availability import campaign_availability
    db,m,staff,store,p=lifecycle_db
    monkeypatch.setattr(readiness,'merchant_acquisition_ready',lambda *a:True)
    now=utcnow()
    assert campaign_availability(db,p,now=now)['available']
    promo=Promotion(merchant_id=m.id,program_id=p.id,headline='Ended',message='Ended',
        status='published',published_at=now-timedelta(days=2),expires_at=now-timedelta(seconds=1))
    db.add(promo);db.commit()
    assert business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)==[]
    with pytest.raises(HTTPException) as exc:
        business_main.join_program(p.id,consumer_id='customer-a',db=db)
    assert exc.value.status_code==404
    assert campaign_availability(db,p,now=now)['available'] is False
    promo.expires_at=now+timedelta(days=1);db.commit()
    result=business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)
    assert len(result)==1 and result[0]['campaign_expires_at']
    assert business_main.join_program(p.id,consumer_id='customer-a',db=db)['already_joined'] is False
    promo.status='paused';db.commit()
    assert business_main.discover(latitude=None,longitude=None,radius_km=10,db=db)==[]
    assert db.scalar(select(Membership).where(Membership.program_id==p.id)) is not None
