"""End-to-end isolated DB regression for reusable loyalty cycles.

A redeemed one-use voucher is *not* reused. The next cycle starts only
after a fresh customer join, and only if no stamps, pending receipt review
or unredeemed vouchers remain. All redemption ledger rows are retained.
"""
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from business.db import Base
from business import main
from business.models import (Merchant, Staff, Store, Program, Membership,
                             Reward, ReceiptClaim, utcnow)
from business.models_v067 import DiscountRedemption
from business.loyalty_cycles_v0618 import close_completed_cycle


@pytest.fixture
def scenario():
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine,autoflush=False,expire_on_commit=False) as db:
        merchant=Merchant(name='Cafe',status='active')
        db.add(merchant);db.flush()
        staff=Staff(merchant_id=merchant.id,email='owner@example.test',
                    password_hash='unused',role='owner',active=True)
        store=Store(merchant_id=merchant.id,name='Cafe',address='',
                    latitude=44.4,longitude=26.1)
        db.add_all([staff,store]);db.flush()
        program=Program(merchant_id=merchant.id,store_id=store.id,
                        title='3 coffees',description='Three visits',
                        stamps_required=3,min_purchase_minor=100,
                        reward_minor=500,currency='RON',status='published')
        db.add(program);db.flush()
        customer='test-consumer-1'
        member=Membership(consumer_id=customer,program_id=program.id,stamps=0)
        reward=Reward(merchant_id=merchant.id,program_id=program.id,
                      consumer_id=customer,status='reserved',
                      redemption_code='DEADBEEF2026',
                      reserved_until=utcnow()+timedelta(minutes=5))
        db.add_all([member,reward]);db.commit()
        yield db,staff,program,member,reward,customer
    engine.dispose()


def confirm(db,staff,code='DEADBEEF2026'):
    return main.confirm_redemption_code(
      main.RedemptionSaleIn(code=code,sale_reference='paid-in-shop-112',
                            sale_amount_minor=1999),
      staff=staff,db=db)


def test_redeeming_last_voucher_reopens_join_without_losing_history(scenario):
    db,staff,program,member,reward,customer=scenario
    result=confirm(db,staff)
    assert result['status']=='redeemed'
    assert result['can_join_again'] is True
    assert db.get(Membership,member.id) is None
    assert db.get(Reward,reward.id).status=='redeemed'
    ledger=db.scalar(select(DiscountRedemption).where(DiscountRedemption.reward_id==reward.id))
    assert ledger and ledger.sale_reference=='paid-in-shop-112'
    assert main.customer_memberships(consumer_id=customer,db=db)['memberships']==[]
    new_join=main.join_program(program.id,consumer_id=customer,db=db)
    assert new_join['already_joined'] is False
    assert new_join['stamps']==0
    again=main.join_program(program.id,consumer_id=customer,db=db)
    assert again['already_joined'] is True
    assert db.get(Reward,reward.id).status=='redeemed'


def test_new_join_is_scoped_to_same_customer_and_program(scenario):
    db,staff,program,member,reward,customer=scenario
    confirm(db,staff)
    assert main.customer_memberships(consumer_id='another-user',db=db)['memberships']==[]
    main.join_program(program.id,consumer_id=customer,db=db)
    assert len(main.customer_memberships(consumer_id=customer,db=db)['memberships'])==1
    assert main.customer_memberships(consumer_id='another-user',db=db)['memberships']==[]


@pytest.mark.parametrize('blocker',('stamps','pending','available','reserved'))
def test_redemption_does_not_forfeit_other_active_entitlements(scenario,blocker):
    db,staff,program,member,reward,customer=scenario
    if blocker=='stamps':
        member.stamps=1
    elif blocker=='pending':
        db.add(ReceiptClaim(merchant_id=staff.merchant_id,program_id=program.id,
          consumer_id=customer,source_system='pruvs',external_receipt_id='r-pending',
          amount_minor=1200,status='pending'))
    else:
        db.add(Reward(merchant_id=staff.merchant_id,program_id=program.id,
          consumer_id=customer,status=blocker))
    db.commit()
    result=confirm(db,staff)
    assert result['can_join_again'] is False
    assert db.get(Membership,member.id) is not None


def test_double_redemption_cannot_start_another_cycle(scenario):
    db,staff,program,member,reward,customer=scenario
    confirm(db,staff)
    with pytest.raises(HTTPException) as err:
        confirm(db,staff)
    assert err.value.status_code==409
    assert db.scalar(select(DiscountRedemption).where(DiscountRedemption.reward_id==reward.id))


def test_cycle_cleanup_requires_a_membership(scenario):
    db,staff,program,member,reward,customer=scenario
    db.delete(member);db.flush()
    assert close_completed_cycle(db,consumer_id=customer,program_id=program.id) is False


def test_core_leave_forwards_explicit_forfeiture_confirmation(monkeypatch):
    from app.react_app import loyalty_api

    program_id=str(uuid4())
    api=FastAPI()
    api.include_router(loyalty_api.router)
    api.dependency_overrides[loyalty_api.current]=lambda:(SimpleNamespace(id=71),None)
    calls=[]

    def bridge(path,*,method,user_id,body):
        calls.append((path,method,user_id,body))
        if not body or not body['confirm_forfeit']:
            raise HTTPException(409,'Confirmation required')
        return {'left':True}

    monkeypatch.setattr(loyalty_api,'call_business',bridge)
    with TestClient(api) as client:
        endpoint='/api/v1/loyalty/programs/'+program_id+'/leave'
        assert client.post(endpoint).status_code==409
        response=client.post(endpoint,json={'confirm_forfeit':True})
        assert response.status_code==200
        assert response.json()=={'left':True}
    business_path='/v1/customer/programs/'+program_id+'/leave'
    assert calls==[(business_path,'POST',71,None),
                   (business_path,'POST',71,{'confirm_forfeit':True})]


def test_voucher_purchase_totals_include_all_pages_and_isolate_customers(scenario):
    db,staff,program,member,reward,customer=scenario
    confirm(db,staff)
    for n in range(105):
        extra=Reward(merchant_id=staff.merchant_id,program_id=program.id,
                     consumer_id=customer,status='redeemed')
        db.add(extra);db.flush()
        db.add(DiscountRedemption(reward_id=extra.id,merchant_id=staff.merchant_id,
             program_id=program.id,consumer_id=customer,staff_id=staff.id,
             sale_reference=f'purchase-{n}',sale_amount_minor=1000,discount_minor=100,
             currency='EUR' if n==0 else 'RON',verification_source='merchant_attested'))
    foreign=Reward(merchant_id=staff.merchant_id,program_id=program.id,consumer_id='other',status='redeemed')
    unused=Reward(merchant_id=staff.merchant_id,program_id=program.id,consumer_id=customer,status='available')
    db.add_all([foreign,unused]);db.flush()
    db.add(DiscountRedemption(reward_id=foreign.id,merchant_id=staff.merchant_id,
           program_id=program.id,consumer_id='other',staff_id=staff.id,
           sale_reference='foreign',sale_amount_minor=5000,discount_minor=999,
           currency='RON',verification_source='merchant_attested'))
    db.commit()
    from sqlalchemy import event
    statements=[]
    def count(*args):
        statements.append(1)
    db.expunge_all()
    event.listen(db.bind,'before_cursor_execute',count)
    try:
        first=main.customer_voucher_purchases(offset=0,consumer_id=customer,db=db)
        assert len(statements)==2
        statements.clear()
        report=main.merchant_reconciliation(100,staff,db)
        assert len(statements)==2
    finally:
        event.remove(db.bind,'before_cursor_execute',count)
    assert len(report['rows'])==100
    assert {t['currency']:t['discount_minor'] for t in report['totals']}=={'EUR':100,'RON':11899}
    assert first['rows'][0]['program_store_name']=='Cafe'
    assert first['count']==106
    assert len(first['rows'])==50 and first['next_offset']==50
    totals={row['currency']:row for row in first['totals']}
    assert totals['RON']['discount_minor']==10900
    assert totals['EUR']['discount_minor']==100
    last=main.customer_voucher_purchases(offset=100,consumer_id=customer,db=db)
    assert last['totals']==first['totals']
    assert len(last['rows'])==6 and last['next_offset'] is None
    other=main.customer_voucher_purchases(offset=0,consumer_id='other',db=db)
    assert other['count']==1 and other['totals'][0]['discount_minor']==999
    assert main.customer_voucher_purchases(offset=0,consumer_id='unknown',db=db)['totals']==[]


def test_voucher_purchase_bridge_uses_authenticated_customer(monkeypatch):
    from app.react_app import loyalty_api
    calls=[]
    def bridge(path,**kwargs):
        calls.append((path,kwargs))
        return {'rows':[],'totals':[],'count':0,'next_offset':None}
    monkeypatch.setattr(loyalty_api,'call_business',bridge)
    loyalty_api.voucher_purchases(offset=50,identity=(SimpleNamespace(id=71),None))
    assert calls==[('/v1/customer/voucher-purchases',{'user_id':71,'params':{'offset':50}})]


def test_reservations_scoped_stable_and_repair_missing_expiry(scenario):
    db,staff,program,member,reward,customer=scenario
    with pytest.raises(HTTPException) as exc:
        main.reserve_reward(reward.id,'someone-else',db)
    assert exc.value.status_code==404
    assert main.reserve_reward(reward.id,customer,db)['code']=='DEADBEEF2026'
    reward.reserved_until=None
    db.commit()
    fresh=main.reserve_reward(reward.id,customer,db)
    assert fresh['code']!='DEADBEEF2026'
    assert main.reserve_reward(reward.id,customer,db)==fresh
    confirm(db,staff,fresh['code'])
    with pytest.raises(HTTPException) as exc:
        main.reserve_reward(reward.id,customer,db)
    assert exc.value.status_code==409


def test_conflicting_confirmation_rolls_back(scenario,monkeypatch):
    from sqlalchemy.exc import IntegrityError
    db,staff,program,member,reward,customer=scenario
    def conflict(*args,**kwargs):
        raise IntegrityError('duplicate',{},Exception())
    with monkeypatch.context() as patch:
        patch.setattr(db,'flush',conflict)
        with pytest.raises(HTTPException) as exc:
            confirm(db,staff)
    assert exc.value.status_code==409
    assert reward.status=='reserved'
    assert db.scalar(select(DiscountRedemption)) is None


def test_earned_reward_details_survive_paused_discovery(scenario):
    db,staff,program,member,reward,customer=scenario
    program.status='paused'
    db.commit()
    row,=main.wallet(customer,db)['rewards']
    assert (row['merchant_name'],row['program_title'])==('Cafe','3 coffees')
    assert (row['reward_minor'],row['currency'])==(500,'RON')
    assert main.wallet('other-customer',db)['rewards']==[]


def test_complete_package_not_starved_by_incomplete_queue(scenario):
    from business.receipt_packages_v0618 import receipt_packages
    from business.models_v06 import ReceiptEvidenceAccess
    from sqlalchemy import event
    db,staff,program,member,reward,customer=scenario
    for n in range(201):
        consumer=f'customer-number-{n:010}'
        db.add(Membership(consumer_id=consumer,program_id=program.id,stamps=0))
        for j in range(3 if n==200 else 1):
            db.add(ReceiptClaim(consumer_id=consumer,merchant_id=staff.merchant_id,
                program_id=program.id,amount_minor=2500,external_receipt_id=consumer+str(j)))
    db.commit()
    calls=[]
    def count(*args):
        calls.append(1)
    event.listen(db.bind,'before_cursor_execute',count)
    try:
        packages=receipt_packages(staff,db)
        assert len(calls)<=4
    finally:
        event.remove(db.bind,'before_cursor_execute',count)
    first=packages[0]
    assert first['consumer_id']==consumer and first['ready_for_review']
    assert not first['ready_to_approve']
    assert len(first['items'])==3 and sum(len(p['items']) for p in packages)==200
    for item in first['items']:
        db.add(ReceiptEvidenceAccess(claim_id=item['claim_id'],merchant_id=staff.merchant_id,
                                    staff_id=staff.id,action='package_view'))
    db.commit()
    assert receipt_packages(staff,db)[0]['ready_to_approve']
    colleague=SimpleNamespace(id='another-manager',merchant_id=staff.merchant_id,role='manager')
    assert not receipt_packages(colleague,db)[0]['ready_to_approve']


def test_lost_confirmation_recovers_from_ledger_without_redeeming_again(scenario):
    db,staff,program,member,reward,customer=scenario
    before=main.redemption_status(reward.id,staff=staff,db=db)
    assert before['status']=='not_confirmed' and before['can_retry']
    result=confirm(db,staff)
    assert db.get(Reward,reward.id).redemption_code is None
    status=main.redemption_status(reward.id,staff=staff,db=db)
    assert status['status']=='redeemed'
    assert status['reconciliation_id']==result['reconciliation_id']
    assert status['discount_minor']==500
    assert status['sale_amount_minor']==1999
    foreign=SimpleNamespace(merchant_id='other',role='owner')
    with pytest.raises(HTTPException) as exc:
        main.redemption_status(reward.id,staff=foreign,db=db)
    assert exc.value.status_code==404
    assert len(db.scalars(select(DiscountRedemption)).all())==1


def test_verified_code_amount_is_server_authoritative_and_distinct(scenario,monkeypatch):
    from business.models import PurchaseCode
    import hashlib
    monkeypatch.setenv('PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED','true')
    db,staff,program,member,reward,customer=scenario
    code='A'*24
    purchase=PurchaseCode(merchant_id=staff.merchant_id,program_id=program.id,
        code_hash=hashlib.sha256(code.encode()).hexdigest(),amount_minor=1999,
        expires_at=utcnow()+timedelta(minutes=5))
    db.add(purchase);db.commit()
    with pytest.raises(HTTPException):
        main.confirm_redemption_code(main.RedemptionSaleIn(code='DEADBEEF2026',
            purchase_code=code,sale_amount_minor=2000),staff=staff,db=db)
    db.rollback()
    result=main.confirm_redemption_code(main.RedemptionSaleIn(code='DEADBEEF2026',
        reward_id=reward.id,purchase_code=code,sale_amount_minor=1999),staff=staff,db=db)
    ledger=db.get(DiscountRedemption,result['reconciliation_id'])
    assert ledger.sale_reference=='pruvs-purchase:'+purchase.id
    assert code not in ledger.sale_reference
    assert ledger.verification_source=='merchant_attested'
