"""Direct customer-consented receipt submissions, plus legacy receipt codes.
Only merchant approval of a reviewed complete package can award a voucher.
"""
import hashlib
import os
import re
from datetime import timedelta
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import get_db
from .campaign_availability import campaign_accepts_new_activity
from .config import get_settings
from .models import Merchant,Program,Membership,ReceiptClaim,Reward,Store,Staff,utcnow
from .models_v06 import ReceiptEvidence
from .models_v12 import CustomerClaimCode
from .pilot_v05 import pilot_enabled,aware,program_is_discoverable
from .pilot_v06 import EvidenceIn,safe_image,require_receipt_location,receipt_policy
from .security import merchant_actor,customer_actor,decode
router=APIRouter(tags=['Pruvs v1.2 customer claim codes'])

def ready():
    pilot_enabled()
    if os.getenv('PRUVS_BUSINESS_CUSTOMER_CODES_V12_ENABLED','false').lower()!='true':
        raise HTTPException(503,'Customer receipt codes pilot is not enabled')

from .pilot_enrollment_v0612 import program_pilot_allowed
from .pilot_readiness_v069 import merchant_receipt_report

class CustomerReceiptIn(BaseModel):
    program_id:str=Field(min_length=36,max_length=36)
    receipt_proof:str=Field(min_length=60,max_length=4096)
    evidence:EvidenceIn

class CustomerClaimIn(CustomerReceiptIn):
    code_hash:str=Field(pattern=r'^[a-f0-9]{64}$')

class CodeLookup(BaseModel):
    code:str=Field(min_length=24,max_length=40)

def require_active_program_location(db, program):
    merchant = db.get(Merchant, program.merchant_id)
    store = db.get(Store, program.store_id)
    if not program_is_discoverable(program, merchant, store):
        raise HTTPException(409, 'Store or merchant unavailable')

@router.get('/v1/customer/pilot/programs/{program_id}/receipt-eligibility-v12')
def eligible(program_id:str,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    ready()
    p=db.get(Program,program_id)
    if not p:
        return {'eligible':False,'reason':'program_unavailable'}
    if p.status!='published':
        return {'eligible':False,'reason':'program_not_published','program_id':p.id}
    if not campaign_accepts_new_activity(db,p):
        return {'eligible':False,'reason':'campaign_expired','program_id':p.id}
    if not program_pilot_allowed(db,p):
        return {'eligible':False,'reason':'program_approval_required','program_id':p.id,'store_id':p.store_id}
    readiness=merchant_receipt_report(db,p.merchant_id,p.id)
    if not readiness['receipt_review_ready']:
        return {'eligible':False,'reason':'receipt_pilot_not_ready','program_id':p.id,
                'blocked_by':readiness.get('blocked_by',[])}
    member=db.scalar(select(Membership).where(Membership.program_id==p.id,Membership.consumer_id==consumer_id))
    if not member:
        return {'eligible':False,'reason':'membership_required','program_id':p.id}
    try:
        require_active_program_location(db,p)
    except HTTPException:
        return {'eligible':False,'reason':'location_unavailable','program_id':p.id,'store_id':p.store_id}
    return {'eligible':True,'reason':'eligible','program_id':p.id,'store_id':p.store_id,
            'currency':p.currency,'min_purchase_minor':p.min_purchase_minor,
            'location':receipt_policy(db.get(Store,p.store_id))}

@router.post('/v1/customer/pilot/claims/v12/customer-code',status_code=201)
def create_customer_code(payload:CustomerClaimIn,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    return _submit_customer_receipt(payload,consumer_id,db,with_code=True)

@router.post('/v1/customer/pilot/claims/submit',status_code=201)
def submit_customer_receipt(payload:CustomerReceiptIn,consumer_id:str=Depends(customer_actor),db:Session=Depends(get_db)):
    return _submit_customer_receipt(payload,consumer_id,db,with_code=False)

def _submit_customer_receipt(payload,consumer_id,db,*,with_code):
    ready()
    p=db.get(Program,payload.program_id)
    if not p or p.status!='published' or not campaign_accepts_new_activity(db,p) or not program_pilot_allowed(db,p) or not merchant_receipt_report(db,p.merchant_id,p.id)['receipt_review_ready']:
        raise HTTPException(404,'Program unavailable')
    membership_id=db.scalar(select(Membership.id).where(
        Membership.program_id==p.id,Membership.consumer_id==consumer_id))
    if not membership_id:raise HTTPException(403,'Join the loyalty program first')
    require_active_program_location(db,p)
    if payload.evidence.consent is not True:raise HTTPException(422,'Explicit receipt-sharing consent required')
    proof=decode(payload.receipt_proof,get_settings().pruvs_bridge_secret,
                 'pruvs-core','pruvs-business','receipt_proof_v06')
    if (proof.get('sub')!=consumer_id or proof.get('store_id')!=p.store_id
        or proof.get('currency')!=p.currency or proof.get('consent') is not True):
        raise HTTPException(403,'Receipt verification mismatch')
    require_receipt_location(proof,db.get(Store,p.store_id))
    amount=proof.get('amount_minor')
    if type(amount) is not int or amount<=0 or amount>10_000_000 or amount<p.min_purchase_minor:
        raise HTTPException(422,'Receipt amount not eligible')
    rid=proof.get('receipt_id')
    if not isinstance(rid,str) or not re.fullmatch('[a-f0-9]{64}',rid):
        raise HTTPException(422,'Invalid receipt reference')
    img=safe_image(payload.evidence.image_base64)
    sha=hashlib.sha256(img).hexdigest()
    label=payload.evidence.merchant_label.strip()
    if (proof.get('evidence_sha256')!=sha or proof.get('merchant_label')!=label
        or proof.get('receipt_date','')!=payload.evidence.receipt_date):
        raise HTTPException(403,'Receipt preview differs from consented signed evidence')
    existing=db.scalar(select(ReceiptClaim).where(ReceiptClaim.source_system=='pruvs',
                                             ReceiptClaim.external_receipt_id==rid).with_for_update())
    expiry=utcnow()+timedelta(minutes=20)
    if existing:
        if (existing.consumer_id!=consumer_id or existing.program_id!=p.id or existing.status!='pending'):
            raise HTTPException(409,'Receipt already claimed')
        evidence=db.get(ReceiptEvidence,existing.id)
        if (existing.merchant_id!=p.merchant_id or existing.amount_minor!=amount or not evidence
            or evidence.image_sha256!=sha or evidence.merchant_label!=label
            or evidence.receipt_date!=payload.evidence.receipt_date):
            raise HTTPException(409,'Pending receipt evidence has changed; contact the merchant instead of reissuing a code')
        if not with_code:
            return {'claim_id':existing.id,'status':'pending','already_submitted':True}
        code=db.get(CustomerClaimCode,existing.id)
        if not code:raise HTTPException(409,'Use the existing merchant receipt verification flow')
        code.code_hash=payload.code_hash;code.expires_at=expiry
        code.unlocked_by_staff=None;code.unlocked_at=None
        db.commit()
        return {'claim_id':existing.id,'status':'pending','expires_at':expiry.isoformat(),'rotated':True}
    # Serialize new receipts with other submissions, package approvals and
    # leaving. Recheck the same membership so an in-flight request cannot add
    # a receipt to a cycle the customer has already left or restarted.
    member=db.scalar(select(Membership).where(Membership.id==membership_id).with_for_update())
    if not member:raise HTTPException(409,'Loyalty membership changed. Refresh before submitting this receipt.')
    pending_count=db.scalar(select(func.count(ReceiptClaim.id)).where(
        ReceiptClaim.consumer_id==consumer_id,ReceiptClaim.program_id==p.id,
        ReceiptClaim.status=='pending')) or 0
    if pending_count+member.stamps>=p.stamps_required:
        raise HTTPException(409,'All required receipts are linked. Merchant package review must finish before adding more.')
    awaiting_reward=db.scalar(select(Reward.id).where(
        Reward.consumer_id==consumer_id,Reward.program_id==p.id,
        Reward.status.in_(('available','reserved'))).limit(1))
    if awaiting_reward:
        raise HTTPException(409,'Redeem the existing voucher before beginning another receipt package')
    claim=ReceiptClaim(merchant_id=p.merchant_id,program_id=p.id,consumer_id=consumer_id,
                       external_receipt_id=rid,amount_minor=amount,source_system='pruvs',status='pending')
    try:
        db.add(claim);db.flush()
        db.add(ReceiptEvidence(claim_id=claim.id,merchant_id=p.merchant_id,
          merchant_label=label,receipt_date=payload.evidence.receipt_date,image_jpeg=img,image_sha256=sha))
        if with_code:
            db.add(CustomerClaimCode(claim_id=claim.id,merchant_id=p.merchant_id,
              code_hash=payload.code_hash,expires_at=expiry))
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Receipt already claimed or code conflict') from None
    return {'claim_id':claim.id,'status':'pending',**({'expires_at':expiry.isoformat()} if with_code else {})}

@router.post('/v1/merchant/claims/customer-code-v12/lookup')
def lookup_customer_code(body:CodeLookup,staff:Staff=Depends(merchant_actor),db:Session=Depends(get_db)):
    ready()
    code=body.code.replace('-','').strip().upper()
    if code.startswith('PRV'):code=code[3:]
    if not re.fullmatch('[A-F0-9]{24}',code):raise HTTPException(404,'Invalid or expired receipt claim code')
    digest=hashlib.sha256(('v12:'+code).encode('ascii')).hexdigest()
    row=db.scalar(select(CustomerClaimCode).where(CustomerClaimCode.code_hash==digest,
                        CustomerClaimCode.merchant_id==staff.merchant_id).with_for_update())
    if not row or aware(row.expires_at)<utcnow():
        raise HTTPException(404,'Invalid or expired receipt claim code')
    claim=db.get(ReceiptClaim,row.claim_id)
    if not claim or claim.status!='pending' or claim.merchant_id!=staff.merchant_id:
        raise HTTPException(409,'Receipt claim is no longer pending')
    row.unlocked_by_staff=staff.id;row.unlocked_at=utcnow()
    db.commit()
    return {'claim_id':row.claim_id,'status':'pending'}

def require_code_unlock(db,claim,staff):
    from .receipt_claim_access_v0610 import code_is_unlocked
    row=db.get(CustomerClaimCode,claim.id)
    if row and (row.merchant_id!=staff.merchant_id
                or not code_is_unlocked(row,staff.id)):
        raise HTTPException(403,'Enter the customer receipt claim code before viewing the image')
