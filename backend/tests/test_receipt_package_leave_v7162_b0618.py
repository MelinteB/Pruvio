"""Current-version regression tests: leave forfeiture and all-or-nothing QR packages."""
import base64
import hashlib
import io
from datetime import timedelta
from pathlib import Path

import jwt
import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.react_app.loyalty_gateway import pseudonym
from business.db import Base
from business.models import Merchant, Staff, Store, Program, Membership, ReceiptClaim, Reward, utcnow
from business.models_v06 import ReceiptEvidence, ReceiptEvidenceAccess
from business.models_v12 import CustomerClaimCode
from business import main as business_main
from business import pilot_v06, pilot_v12
from business import receipt_packages_v0618 as packages


@pytest.fixture
def context(monkeypatch):
    monkeypatch.setattr(packages, 'require_reward_schema', lambda db: None)
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        merchant = Merchant(name='Coffee test merchant', status='active')
        db.add(merchant)
        db.flush()
        staff = Staff(merchant_id=merchant.id, email='owner@example.test',
                      password_hash='x', role='owner', active=True)
        store = Store(merchant_id=merchant.id, name='Downtown',
                      address='Bucharest', latitude=44.43, longitude=26.10, active=True)
        db.add_all([staff, store])
        db.flush()
        program = Program(merchant_id=merchant.id, store_id=store.id,
                          title='Three verified receipts', description='',
                          stamps_required=3, min_purchase_minor=1000,
                          reward_minor=1500, currency='RON', status='published')
        db.add(program)
        db.flush()
        member = Membership(consumer_id='consumer-A-123456789abcdef01234567890', program_id=program.id, stamps=0)
        db.add(member)
        db.commit()
        yield db, merchant, staff, program, member
    engine.dispose()


def insert_receipts(db, merchant, staff, program, count=3):
    claims = []
    now = utcnow()
    for n in range(count):
        claim = ReceiptClaim(merchant_id=merchant.id, program_id=program.id,
                             consumer_id='consumer-A-123456789abcdef01234567890', external_receipt_id='signed-'+str(n),
                             source_system='pruvs', amount_minor=2500, status='pending')
        db.add(claim)
        db.flush()
        db.add(ReceiptEvidence(
            claim_id=claim.id, merchant_id=merchant.id, merchant_label='Coffee test merchant',
            receipt_date='2026-11-19',
            image_jpeg=b'\xff\xd8\xff'+b'x'*500+b'\xff\xd9',
            image_sha256='a'*64
        ))
        unlocked_at=now-timedelta(minutes=2)
        db.add(CustomerClaimCode(
            claim_id=claim.id, merchant_id=merchant.id,
            code_hash=(str(n+1)*64), expires_at=now+timedelta(minutes=10),
            unlocked_by_staff=staff.id, unlocked_at=unlocked_at
        ))
        db.add(ReceiptEvidenceAccess(
            claim_id=claim.id, staff_id=staff.id, merchant_id=merchant.id,
            action='view', at=now-timedelta(minutes=1)
        ))
        claims.append(claim)
    db.commit()
    return claims


@pytest.fixture
def signed_receipts(context, monkeypatch):
    db, merchant, staff, program, member = context
    monkeypatch.setenv('PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED', 'true')
    monkeypatch.setenv('PRUVS_BUSINESS_CUSTOMER_CODES_V12_ENABLED', 'true')
    monkeypatch.setenv('PRUVS_BUSINESS_V06_REQUIRE_EVIDENCE', 'true')
    monkeypatch.setenv('PRUVS_BUSINESS_PILOT_DB_ENROLLMENT_ENABLED', 'false')
    monkeypatch.setenv('PRUVS_BUSINESS_V06_PILOT_MERCHANT_IDS', merchant.id)
    secret = pilot_v12.get_settings().pruvs_bridge_secret
    user_id = 42
    member.consumer_id = pseudonym(secret, 'customer-v1', user_id)
    db.commit()

    image_buffer = io.BytesIO()
    Image.new('RGB', (100, 160), 'white').save(image_buffer, format='JPEG')
    image = image_buffer.getvalue()
    image_hash = hashlib.sha256(image).hexdigest()
    evidence = pilot_v12.EvidenceIn(
        consent=True, merchant_label=merchant.name, receipt_date='2026-11-19',
        image_base64=base64.b64encode(image).decode('ascii'),
    )

    def receipt(case_id):
        code = f'{case_id:024X}'
        now = utcnow()
        proof = jwt.encode({
            'iss': 'pruvs-core', 'aud': 'pruvs-business', 'typ': 'receipt_proof_v06',
            'sub': member.consumer_id, 'receipt_id': pseudonym(secret, 'receipt-v1', f'{user_id}:{case_id}'),
            'store_id': program.store_id, 'amount_minor': 2500, 'currency': 'RON',
            'consent': True, 'evidence_sha256': image_hash,
            'merchant_label': merchant.name, 'receipt_date': evidence.receipt_date,
            'iat': now, 'exp': now + timedelta(minutes=5), 'jti': f'test-claim-{case_id}',
        }, secret, algorithm='HS256')
        payload = pilot_v12.CustomerClaimIn(
            program_id=program.id,
            code_hash=hashlib.sha256(('v12:' + code).encode('ascii')).hexdigest(),
            receipt_proof=proof, evidence=evidence,
        )
        return code, payload

    return receipt


def test_new_receipt_cannot_be_submitted_after_original_membership_disappears(
        context, signed_receipts, monkeypatch):
    db, _, _, _, member = context
    _, payload = signed_receipts(1)
    consumer_id = member.consumer_id
    scalar = db.scalar

    def simulate_leave_before_lock(statement):
        sql = str(statement.compile(dialect=postgresql.dialect()))
        if 'FROM loyalty_memberships' in sql and 'FOR UPDATE' in sql:
            db.delete(member)
            db.flush()
        return scalar(statement)

    monkeypatch.setattr(db, 'scalar', simulate_leave_before_lock)
    with pytest.raises(HTTPException) as exc:
        pilot_v12.create_customer_code(payload, consumer_id=consumer_id, db=db)
    assert exc.value.status_code == 409
    assert db.scalars(select(ReceiptClaim)).all() == []


@pytest.mark.parametrize('unavailable', ['store', 'merchant', 'foreign_store'])
def test_stale_receipt_link_cannot_use_unavailable_program_location(
        context, signed_receipts, unavailable):
    db, merchant, _, program, member = context
    _, payload = signed_receipts(1)
    store = db.get(Store, program.store_id)
    if unavailable == 'store':
        store.active = False
    elif unavailable == 'merchant':
        merchant.status = 'paused'
    else:
        foreign_merchant = Merchant(name='Other merchant', status='active')
        db.add(foreign_merchant)
        db.flush()
        store.merchant_id = foreign_merchant.id
    db.commit()

    eligibility=pilot_v12.eligible(program.id,consumer_id=member.consumer_id,db=db)
    assert eligibility['eligible'] is False
    assert eligibility['reason']=='location_unavailable'
    with pytest.raises(HTTPException) as submission:
        pilot_v12.create_customer_code(payload, consumer_id=member.consumer_id, db=db)
    assert submission.value.status_code == 409
    assert db.scalars(select(ReceiptClaim)).all() == []


def test_signed_receipts_require_capacity_and_each_staff_review_before_reward(
        context, signed_receipts):
    db, _, staff, program, member = context
    claim_ids = []
    for case_id in range(1, 4):
        code, payload = signed_receipts(case_id)
        claim = pilot_v12.create_customer_code(payload, consumer_id=member.consumer_id, db=db)
        claim_ids.append(claim['claim_id'])
        assert pilot_v12.lookup_customer_code(
            pilot_v12.CodeLookup(code=code), staff=staff, db=db
        )['claim_id'] == claim['claim_id']
        assert pilot_v06.merchant_evidence(claim['claim_id'], staff=staff, db=db).status_code == 200

    _, extra = signed_receipts(4)
    with pytest.raises(HTTPException) as exc:
        pilot_v12.create_customer_code(extra, consumer_id=member.consumer_id, db=db)
    assert exc.value.status_code == 409
    assert db.scalars(select(Reward)).all() == []

    result = packages.approve_receipt_package(
        packages.PackageApproval(program_id=program.id, consumer_id=member.consumer_id,
                                 claim_ids=claim_ids),
        staff=staff, db=db,
    )
    assert result['approved_receipts'] == 3
    assert result['reward_awarded']

    _, prior_receipt = signed_receipts(1)
    with pytest.raises(HTTPException) as exc:
        pilot_v12.create_customer_code(prior_receipt, consumer_id=member.consumer_id, db=db)
    assert exc.value.status_code == 409
    assert len(db.scalars(select(Reward)).all()) == 1


def test_leave_requires_consent_for_forfeiture_and_never_releases_receipt_identity(context):
    db, merchant, staff, program, member = context
    claims=insert_receipts(db, merchant, staff, program, count=1)
    member.stamps=1
    voucher=Reward(merchant_id=merchant.id, program_id=program.id,
                   consumer_id='consumer-A-123456789abcdef01234567890', status='reserved',
                   redemption_code='ABCD12345678', reserved_until=utcnow()+timedelta(minutes=5))
    db.add(voucher)
    db.commit()
    with pytest.raises(HTTPException) as exc:
        business_main.leave_program(program.id, body=business_main.LeaveProgramIn(),
                                    consumer_id='consumer-A-123456789abcdef01234567890', db=db)
    assert exc.value.status_code==409
    result=business_main.leave_program(
        program.id, body=business_main.LeaveProgramIn(confirm_forfeit=True),
        consumer_id='consumer-A-123456789abcdef01234567890', db=db)
    assert result['left']
    assert result['forfeited']=={'stamps':1,'pending_receipts':1,'unused_rewards':1}
    assert db.get(Membership,member.id) is None
    assert db.get(ReceiptClaim,claims[0].id).status=='cancelled'
    assert db.get(Reward,voucher.id).status=='forfeited'
    assert db.get(Reward,voucher.id).redemption_code is None
    # Leaving does not delete an old claim or make the same receipt eligible elsewhere.
    db.add(ReceiptClaim(merchant_id=merchant.id, program_id=program.id,
                        consumer_id='consumer-A-123456789abcdef01234567890', source_system='pruvs',
                        external_receipt_id=claims[0].external_receipt_id,
                        amount_minor=2500,status='pending'))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    rejoined=business_main.join_program(program.id,consumer_id='consumer-A-123456789abcdef01234567890',db=db)
    assert rejoined['stamps']==0 and rejoined['already_joined'] is False


def test_merchant_approves_all_three_together_and_creates_single_reward(context):
    db, merchant, staff, program, member = context
    claims=insert_receipts(db, merchant, staff, program)
    found=packages.receipt_packages(staff=staff,db=db)
    assert len(found)==1
    assert found[0]['ready_to_approve'] is True
    assert len(found[0]['items'])==3
    payload=packages.PackageApproval(program_id=program.id,
                                      consumer_id='consumer-A-123456789abcdef01234567890',
                                      claim_ids=[c.id for c in claims])
    result=packages.approve_receipt_package(payload,staff=staff,db=db)
    assert result['approved_receipts']==3
    assert result['reward_awarded'] is True
    assert member.stamps==0
    assert [db.get(ReceiptClaim,c.id).status for c in claims]==['approved']*3
    rewards=db.scalars(select(Reward).where(Reward.program_id==program.id)).all()
    assert len(rewards)==1 and rewards[0].status=='available'
    with pytest.raises(HTTPException) as exc:
        packages.approve_receipt_package(payload,staff=staff,db=db)
    assert exc.value.status_code==409
    assert len(db.scalars(select(Reward)).all())==1


def test_one_unreviewed_or_rotated_qr_blocks_entire_package(context):
    db, merchant, staff, program, member = context
    claims=insert_receipts(db, merchant, staff, program)
    last=claims[-1]
    code=db.get(CustomerClaimCode,last.id)
    code.unlocked_at=utcnow()  # the previous evidence view predates the latest QR unlock
    db.commit()
    result=packages.receipt_packages(staff=staff,db=db)
    assert result[0]['ready_to_approve'] is False
    payload=packages.PackageApproval(program_id=program.id,
                                      consumer_id='consumer-A-123456789abcdef01234567890',
                                      claim_ids=[c.id for c in claims])
    with pytest.raises(HTTPException) as exc:
        packages.approve_receipt_package(payload,staff=staff,db=db)
    assert exc.value.status_code in (403,409)
    assert member.stamps==0
    assert all(db.get(ReceiptClaim,c.id).status=='pending' for c in claims)
    assert db.scalars(select(Reward)).all()==[]


def test_no_partial_package_and_no_single_receipt_shortcut(context,monkeypatch):
    db, merchant, staff, program, member = context
    claims=insert_receipts(db, merchant, staff, program)
    payload=packages.PackageApproval(
        program_id=program.id,consumer_id='consumer-A-123456789abcdef01234567890',
        claim_ids=[claims[0].id,claims[1].id])
    with pytest.raises(HTTPException) as exc:
        packages.approve_receipt_package(payload,staff=staff,db=db)
    assert exc.value.status_code==409
    from business import pilot_readiness_v069
    monkeypatch.setattr(pilot_readiness_v069,'require_reward_schema',lambda db:None)
    with pytest.raises(HTTPException) as exc:
        business_main.approve_claim(claims[0].id,staff=staff,db=db)
    assert exc.value.status_code==409
    assert member.stamps==0
    assert all(db.get(ReceiptClaim,c.id).status=='pending' for c in claims)


def test_customer_and_merchant_interfaces_expose_package_flow():
    root=Path(__file__).resolve().parents[1]
    customer=(root/'frontend/src/Rewards.jsx').read_text()
    business=(root/'business_frontend/src/ReceiptInbox.jsx').read_text()
    assert 'Receipts linked to this campaign' in customer
    assert 'confirm_forfeit:true' in customer
    assert 'CustomerReceiptCode' in customer
    assert 'Approve entire package' in business
    assert "'/v1/merchant/claims/packages/'+action" in business


def test_direct_receipts_need_no_qr_and_issue_only_one_voucher_after_complete_review(context,signed_receipts):
    db,merchant,staff,program,member=context
    ids=[]
    for number in range(3):
        _,old_payload=signed_receipts(number+100)
        submission=pilot_v12.CustomerReceiptIn.model_validate(old_payload.model_dump())
        result=pilot_v12.submit_customer_receipt(submission,consumer_id=member.consumer_id,db=db)
        ids.append(result['claim_id'])
        assert 'display_code' not in result
        packet=packages.receipt_packages(staff=staff,db=db)[0]
        assert packet['ready_for_review'] is (number==2)
        assert not packet['ready_to_approve']
        assert db.scalars(select(Reward)).all()==[]
    assert db.scalars(select(CustomerClaimCode)).all()==[]
    payload=packages.PackageApproval(program_id=program.id,consumer_id=member.consumer_id,claim_ids=ids)
    with pytest.raises(HTTPException):packages.approve_receipt_package(payload,staff=staff,db=db)
    db.rollback()
    with pytest.raises(HTTPException):business_main.approve_claim(ids[0],staff=staff,db=db)
    db.rollback()
    for claim_id in ids:
        response=packages.review_package_receipt(claim_id,payload,staff=staff,db=db)
        assert response.headers['cache-control']=='no-store'
    assert packages.receipt_packages(staff=staff,db=db)[0]['ready_to_approve']
    result=packages.approve_receipt_package(payload,staff=staff,db=db)
    assert result['reward_awarded'] and result['approved_receipts']==3
    rewards=db.scalars(select(Reward)).all()
    assert len(rewards)==1
    voucher=business_main.reserve_reward(rewards[0].id,consumer_id=member.consumer_id,db=db)
    assert voucher['code']
    with pytest.raises(HTTPException):packages.approve_receipt_package(payload,staff=staff,db=db)
    db.rollback()
    assert len(db.scalars(select(Reward)).all())==1


def test_old_pending_receipts_can_be_reviewed_without_reissuing_or_unlocking_qr(context):
    db,merchant,staff,program,member=context
    claims=insert_receipts(db,merchant,staff,program)
    for claim in claims:
        code=db.get(CustomerClaimCode,claim.id)
        code.unlocked_at=None;code.unlocked_by_staff=None;code.expires_at=utcnow()-timedelta(days=1)
    db.commit()
    payload=packages.PackageApproval(program_id=program.id,consumer_id=member.consumer_id,claim_ids=[c.id for c in claims])
    for claim in claims:packages.review_package_receipt(claim.id,payload,staff=staff,db=db)
    result=packages.approve_receipt_package(payload,staff=staff,db=db)
    assert result['reward_awarded']
    assert all(db.get(CustomerClaimCode,c.id).unlocked_at is None for c in claims)


def test_incomplete_or_foreign_receipt_package_cannot_expose_an_image(context):
    db,merchant,staff,program,member=context
    claims=insert_receipts(db,merchant,staff,program,count=2)
    payload=packages.PackageApproval(program_id=program.id,consumer_id=member.consumer_id,claim_ids=[c.id for c in claims])
    with pytest.raises(HTTPException) as error:packages.review_package_receipt(claims[0].id,payload,staff=staff,db=db)
    assert error.value.status_code==409
    foreign=Staff(id='foreign-staff',merchant_id='another-merchant',email='other@example.test',role='owner',password_hash='x')
    with pytest.raises(HTTPException) as error:packages.review_package_receipt(claims[0].id,payload,staff=foreign,db=db)
    assert error.value.status_code==404


def test_package_rejection_does_not_issue_reward_and_shares_reason(context):
    db,merchant,staff,program,member=context
    claims=insert_receipts(db,merchant,staff,program)
    payload=packages.PackageRejection(program_id=program.id,consumer_id=member.consumer_id,
        claim_ids=[c.id for c in claims],reason='Receipt merchant does not match this location')
    for claim in claims:packages.review_package_receipt(claim.id,payload,staff=staff,db=db)
    result=packages.reject_receipt_package(payload,staff=staff,db=db)
    assert result['reward_awarded'] is False
    assert db.scalars(select(Reward)).all()==[]
    assert all(db.get(ReceiptClaim,c.id).status=='rejected' for c in claims)
    assert all(db.get(ReceiptEvidence,c.id).rejection_reason==payload.reason for c in claims)


def test_core_direct_submission_sends_signed_receipt_without_creating_a_receipt_qr(monkeypatch):
    from types import SimpleNamespace
    from app.react_app import loyalty_v06 as core
    monkeypatch.setattr(core,'pilot_ready',lambda *args,**kwargs:None)
    monkeypatch.setenv('PRUVS_LOYALTY_CUSTOMER_CODES_V12_ENABLED','true')
    monkeypatch.setattr(core.receipts,'get_receipt_view',lambda *args,**kwargs:{'currency':'RON','receipt_total':'25.00','merchant_name':'Cafe','receipt_date':'2026-12-02'})
    monkeypatch.setattr(core,'original_photo',lambda *args:b'original')
    monkeypatch.setattr(core,'image_to_jpeg',lambda raw:b'consented-image')
    monkeypatch.setattr(core,'config',lambda:('https://business.example.test','local-test-bridge-secret-'*3))
    calls=[]
    def bridge(path,**kwargs):
        calls.append((path,kwargs))
        if 'receipt-eligibility' in path:return {'eligible':True,'currency':'RON','min_purchase_minor':100,'store_id':'store-1'}
        return {'claim_id':'submitted-claim','status':'pending'}
    monkeypatch.setattr(core,'call_business',bridge)
    case=SimpleNamespace(user_id=99,status='completed')
    result=core.submit_to_campaign(12,core.CustomerCodeRequest(program_id='12345678-1234-4234-9234-1234567890ab',share_consent=True),identity=(SimpleNamespace(id=99),),db=SimpleNamespace(get=lambda *args:case))
    assert result['status']=='pending' and result['claim_id']=='submitted-claim'
    assert 'display_code' not in result
    path,request=calls[-1]
    assert path=='/v1/customer/pilot/claims/submit'
    assert request['user_id']==99
    assert 'code_hash' not in request['body']
    assert request['body']['receipt_proof']
    assert request['body']['evidence']['consent'] is True


def test_package_search_and_paging_keep_complete_groups(context):
    db,merchant,staff,program,member=context
    insert_receipts(db,merchant,staff,program)
    for n in range(7):
        customer='other-customer-'+str(n)+'-abcdef0123456789'
        db.add(Membership(consumer_id=customer,program_id=program.id,stamps=0))
        for i in range(3):
            db.add(ReceiptClaim(merchant_id=merchant.id,program_id=program.id,
                   consumer_id=customer,external_receipt_id=f'other-{n}-{i}',
                   source_system='pruvs',amount_minor=2500,status='pending'))
    db.commit()
    first=packages.receipt_packages_page(offset=0,q='',staff=staff,db=db)
    second=packages.receipt_packages_page(offset=5,q='',staff=staff,db=db)
    assert first['count']==second['count']==8
    assert len(first['rows'])==5 and first['next_offset']==5
    assert len(second['rows'])==3 and second['next_offset'] is None
    found=packages.receipt_packages_page(offset=0,q='signed-1',staff=staff,db=db)
    assert found['count']==1 and len(found['rows'][0]['items'])==3
    assert packages.receipt_packages_page(offset=0,q='nonexistent',staff=staff,db=db)['rows']==[]


def test_completed_receipt_history_pagination_and_scope(context):
    db,merchant,staff,program,member=context
    for i in range(35):
        db.add(ReceiptClaim(merchant_id=merchant.id,program_id=program.id,
            consumer_id=member.consumer_id,external_receipt_id=f'history-{i}',source_system='pruvs',
            amount_minor=2500,status='approved' if i<32 else 'rejected'))
    db.add(ReceiptClaim(merchant_id=merchant.id,program_id=program.id,consumer_id=member.consumer_id,
          external_receipt_id='pending-history',source_system='pruvs',amount_minor=2500,status='pending'))
    other=Merchant(name='Other merchant',status='active');db.add(other);db.flush()
    other_store=Store(merchant_id=other.id,name='Other location',address='Bucharest',latitude=44.4,longitude=26.1,active=True)
    db.add(other_store);db.flush()
    other_program=Program(merchant_id=other.id,store_id=other_store.id,title='Other loyalty',description='',stamps_required=3,min_purchase_minor=1000,reward_minor=500,currency='RON',status='published')
    db.add(other_program);db.flush()
    db.add(ReceiptClaim(merchant_id=other.id,program_id=other_program.id,consumer_id=member.consumer_id,
        external_receipt_id='foreign-history',source_system='pruvs',amount_minor=1000,status='approved'))
    db.commit()
    first=packages.completed_claim_history(offset=0,q='',status='all',staff=staff,db=db)
    assert first['count']==35 and len(first['rows'])==30 and first['next_offset']==30
    second=packages.completed_claim_history(offset=30,q='',status='all',staff=staff,db=db)
    assert len(second['rows'])==5 and second['next_offset'] is None
    assert not {x['claim_id'] for x in first['rows']} & {x['claim_id'] for x in second['rows']}
    assert packages.completed_claim_history(offset=0,q='Downtown',status='rejected',staff=staff,db=db)['count']==3
    assert packages.completed_claim_history(offset=0,q='foreign-history',status='all',staff=staff,db=db)['count']==0
    assert packages.completed_claim_history(offset=0,q='pending-history',status='all',staff=staff,db=db)['count']==0
    assert packages.completed_claim_history(offset=0,q='%',status='all',staff=staff,db=db)['count']==0
    assert 'image_jpeg' not in first['rows'][0] and 'code_hash' not in first['rows'][0]
    from types import SimpleNamespace
    with pytest.raises(HTTPException) as error:
        packages.completed_claim_history(offset=0,q='',status='all',staff=SimpleNamespace(role='staff',merchant_id=merchant.id),db=db)
    assert error.value.status_code==403
