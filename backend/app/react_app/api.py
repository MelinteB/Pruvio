import base64
from typing import Annotated
from app.receipt_upload_guard import wait_for_scan_slot
from app.react_app.receipt_location import parse_location
import csv
import io
import json
import math
import os
import secrets
from datetime import datetime,timedelta
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException,Request,Response,UploadFile,File,Query,Form
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel,Field
from sqlalchemy import String,cast,or_
from app.db.database import get_db
from app.models.user import User
from app.models.case import Case
from app.models.document import Document
from app.models.receipt_fingerprint import ReceiptFingerprint
from app.services.document_service import MAX_FILE_SIZE_BYTES, resolve_document_path, restore_missing_original
from app.services.receipt_duplicates import fingerprint, same_image
from app.models.receipt_item import ReceiptItem
from app.models.receipt_group import ReceiptGroupMembership
from app.models.split_bill_session import SplitBillSession
from app.models.split_bill_participant import SplitBillParticipant
from app.models.react_session import ReactChallenge
from app.models.push_notification import PushEvent
from app.services import account_service as accounts,onboarding_otp_service as onboarding,passkey_service as passkeys
from app.services import standalone_app_service as receipts
from app.react_app import bill_service as bills
from app.services import admin_dashboard_service as dashboard
from app.services.auth_service import authenticate_with_password
from app.services.username_service import update_username
from app.react_app.auth import current,admin,profile,issue,revoke,revoke_user,limit,digest,secure,COOKIE,CSRF_COOKIE
from app.reliability import RELEASE
from app.beta_enrollment import enrollment, require_invitation
router=APIRouter(prefix='/api/v1')


@router.get('/admin/service-window')
def service_metrics(identity=Depends(admin)):
    from app.service_window import window
    return {**window.snapshot(),'enrollment':enrollment().report()}



class Payload(BaseModel):
    data:dict=Field(default_factory=dict)

@router.get('/config')
def config():
    from app.services.receipt_currency_service import CURRENCY_OPTIONS
    return {'version':RELEASE,'registration':enrollment().mode,'passkeys':passkeys.passkeys_enabled(),'passkey_signup':passkeys.passkeys_enabled() and os.getenv('PASSKEY_SIGNUP_ENABLED','false').lower()=='true','currencies':CURRENCY_OPTIONS,
            'support_email':os.getenv('PRUVIO_SUPPORT_EMAIL','')}

@router.get('/me')
def me(request:Request,identity=Depends(current)):
    return {'user':profile(identity[0]),'csrf':request.cookies.get(CSRF_COOKIE,'')}

@router.get('/fx/quote')
def fx_quote(base:str,target:str,amount:str,provider:str='bnr',manual_rate:str|None=None,identity=Depends(current)):
    from app.services.reference_fx import reference_quote
    return reference_quote(amount,base,target,provider,manual_rate)

@router.post('/auth/login')
def login(body:dict,request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'login')
    user=authenticate_with_password(db,str(body.get('identifier',''))[:255],str(body.get('password',''))[:1024])
    return issue(db,user,request,response)

@router.post('/auth/logout')
def logout(response:Response,identity=Depends(current),db=Depends(get_db)):
    revoke(db,identity[1].token_hash);db.commit()
    response.delete_cookie(COOKIE,path='/');response.delete_cookie(CSRF_COOKIE,path='/')
    return {'ok':True}

@router.post('/auth/register')
def register(body:dict,request:Request,db=Depends(get_db),response:Response=None):
    limit(db,request,'registration',10)
    if not body.get('password'):raise ValueError('Password is required.')
    # Registration must work without a supported push browser or OS permission.
    # Only an explicit boolean true is considered notification consent; permission
    # strings supplied by the browser are not a trustworthy proof of delivery.
    notifications_opt_in = body.get('notifications_opt_in') is True
    result=onboarding.start_registration(db,phone_number=body.get('phone_number',''),display_name=body.get('name',''),
        email=body.get('email',''),username=body.get('username',''),password=body.get('password'),
        phone_country=body.get('phone_country','RO'),
        accepted_terms=body.get('accepted_terms') is True,accepted_privacy=body.get('accepted_privacy') is True,
        marketing_opt_in=body.get('marketing_opt_in') is True)
    if body.get('preferred_language') in ('ro', 'en'):
        result['user'].preferred_language = body['preferred_language']
    result['user'].notifications_opt_in=notifications_opt_in
    db.commit()
    if response is not None and result.get('created'):
        from app.react_app.registration_draft import bind
        bind(db,result['user'],response)
    return {'challenge_id':result['challenge_id'],'delivery':result['email_delivery'],'email':result['user'].email}

@router.post('/auth/register/cancel')
def cancel_registration(request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'registration-cancel',15)
    from app.react_app.registration_draft import cancel
    from app.react_app.social_auth import SIGNUP_COOKIE,_clear
    result=cancel(db,request,response)
    _clear(response,SIGNUP_COOKIE)
    response.delete_cookie('pruvs_passkey_signup',path='/api/v1/auth/passkey/signup',secure=secure(),httponly=True,samesite='strict')
    response.delete_cookie('pruvs_webauthn',path='/',secure=secure(),httponly=True,samesite='strict')
    return result

@router.post('/auth/register/resend')
def resend(body:dict,request:Request,db=Depends(get_db)):
    limit(db,request,'registration',10)
    user=onboarding.find_user_by_email(db,str(body.get('email','')))
    if not user or user.status!='pending_join':raise ValueError('No pending registration found.')
    result=onboarding.resend_registration_code(db,user)
    return {k:v for k,v in result.items() if k not in ('user','debug_otp','debug_email_otp')}

@router.post('/auth/register/verify')
def verify_registration(body:dict,request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'verify',30)
    user=onboarding.verify_registration_email(db,body.get('email',''),body.get('code',''),challenge_id=body.get('challenge_id',''))
    return issue(db,user,request,response)

# Direct passkey enrollment: OTP proof remains bound to the same browser and profile.
PASSKEY_SIGNUP_COOKIE = 'pruvs_passkey_signup'

def _passkey_signup_enabled():
    if not passkeys.passkeys_enabled() or os.getenv('PASSKEY_SIGNUP_ENABLED','false').lower() != 'true':
        raise HTTPException(503, 'Passkey enrollment is not available.')

def _signup_context(user, binding):
    return digest(json.dumps([binding,user.id,user.email,user.phone_number,user.name,user.username,user.password_hash,
        bool(user.accepted_terms),bool(user.accepted_privacy)], separators=(',',':')))

def _passkey_signup_user(db, request, body, *, verified=False):
    from app.models.verification_code import VerificationCode
    binding = request.cookies.get(PASSKEY_SIGNUP_COOKIE,'')
    row = db.query(VerificationCode).filter_by(challenge_id=str(body.get('otp_challenge_id') or ''),
        purpose='passkey_registration',status='verified' if verified else 'pending').first()
    user = db.get(User,row.user_id,populate_existing=True) if row else None
    if not binding or not user or user.status != 'pending_join' or user.password_hash or not user.email or not row.context_value or not secrets.compare_digest(row.context_value,_signup_context(user,binding)):
        raise HTTPException(409,'Registration changed or expired. Start again.')
    if row.expires_at < datetime.utcnow():
        raise HTTPException(409,'Registration expired. Start again.')
    require_invitation(user.email)
    return user,row,binding

@router.post('/auth/passkey/signup/start')
def passkey_signup_start(body:dict,request:Request,response:Response,db=Depends(get_db)):
    _passkey_signup_enabled()
    limit(db,request,'passkey-signup',8)
    from app.react_app.social_auth import _has_live_pruvs_session
    if _has_live_pruvs_session(request,db):raise HTTPException(409,'Sign out before creating an account.')
    from app.services.identity_lock import lock_email
    email=onboarding.normalize_email(body.get('email',''))
    require_invitation(email)
    if not email:raise ValueError('Email is required.')
    lock_email(db,email)
    existing=onboarding.find_user_by_email(db,email)
    if existing and existing.password_hash:raise HTTPException(409,'Finish your existing email registration or sign in first.')
    user,created=onboarding.create_or_update_registration_user(db,phone_number=body.get('phone_number',''),
        display_name=body.get('name',''),email=body.get('email',''),username=body.get('username'),
        phone_country=body.get('phone_country','RO'),accepted_terms=body.get('accepted_terms') is True,
        accepted_privacy=body.get('accepted_privacy') is True,marketing_opt_in=body.get('marketing_opt_in') is True,return_created=True)
    if user.password_hash:raise HTTPException(409,'Finish your existing email registration first.')
    if body.get('preferred_language') in ('ro', 'en'):
        user.preferred_language = body['preferred_language']
    user.notifications_opt_in=body.get('notifications_opt_in') is True
    db.commit()
    binding=secrets.token_urlsafe(32)
    row,code=onboarding.create_verification_code(db,user,'email',user.email,'passkey_registration',context_value=_signup_context(user,binding))
    delivery=onboarding._deliver('email',user.email,code,db=db,row=row)
    response.set_cookie(PASSKEY_SIGNUP_COOKIE,binding,httponly=True,secure=secure(),samesite='strict',max_age=900,path='/api/v1/auth/passkey/signup')
    if created:
        from app.react_app.registration_draft import bind
        bind(db,user,response)
    return {'challenge_id':row.challenge_id,'email':user.email,'delivery':delivery}

@router.post('/auth/passkey/signup/options')
def passkey_signup_options(body:dict,request:Request,response:Response,db=Depends(get_db)):
    _passkey_signup_enabled()
    limit(db,request,'passkey-signup-otp',15)
    user,row,binding=_passkey_signup_user(db,request,body)
    onboarding.verify_code(db,destination_type='email',destination=user.email,code=body.get('code',''),
        purpose='passkey_registration',challenge_id=row.challenge_id,user_id=user.id,context_value=_signup_context(user,binding))
    challenge,options=passkeys.begin_passkey_registration(db,user,pending_signup=True)
    return store_challenge(db,challenge,options,'passkey-signup',user.id,response)

@router.post('/auth/passkey/signup/finish')
def passkey_signup_finish(body:dict,request:Request,response:Response,db=Depends(get_db)):
    _passkey_signup_enabled()
    limit(db,request,'passkey-signup-finish',15)
    from app.react_app.social_auth import _has_live_pruvs_session
    if _has_live_pruvs_session(request,db):raise HTTPException(409,'Sign out before completing enrollment.')
    user,row,binding=_passkey_signup_user(db,request,body,verified=True)
    uid=user.id
    challenge=consume(db,request,body.get('challenge_id'),'passkey-signup',uid)
    # Recheck under a row lock after consuming the one-use challenge.
    db.query(User).filter_by(id=uid).with_for_update().populate_existing().one()
    user,row,binding=_passkey_signup_user(db,request,body,verified=True)
    passkeys.complete_passkey_registration(db,user,challenge=challenge,browser_credential=body.get('credential',{}),
        device_name=str(body.get('name','Passkey'))[:120],commit=False)
    user.is_email_verified=True;user.status='active'
    row.status='consumed'
    result=issue(db,user,request,response)
    response.delete_cookie(PASSKEY_SIGNUP_COOKIE,path='/api/v1/auth/passkey/signup',secure=secure(),httponly=True,samesite='strict')
    return result

@router.post('/auth/reset')
def reset(body:dict,request:Request,db=Depends(get_db)):
    limit(db,request,'reset',10)
    result=accounts.request_password_reset(db,body.get('email',''))
    return {k:v for k,v in result.items() if k!='debug_otp'}

@router.post('/auth/reset/confirm')
def reset_confirm(body:dict,request:Request,db=Depends(get_db)):
    limit(db,request,'verify',30)
    user=accounts.confirm_password_reset(db,body.get('email',''),body.get('code',''),body.get('password',''),challenge_id=body.get('challenge_id',''))
    revoke_user(db,user.id);db.commit();return {'ok':True}

@router.post('/auth/passkey/options')
def passkey_login_options(request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'passkey',30)
    challenge,options=passkeys.begin_passkey_authentication()
    return store_challenge(db,challenge,options,'login',None,response)

def store_challenge(db,challenge,options,purpose,user_id,response):
    binding=secrets.token_urlsafe(32);key=secrets.token_urlsafe(24)
    db.add(ReactChallenge(id=key,purpose=purpose,user_id=user_id,challenge=base64.b64encode(challenge).decode(),
        binding_hash=digest(binding),expires_at=datetime.utcnow()+timedelta(minutes=5)));db.commit()
    response.set_cookie('pruvs_webauthn',binding,httponly=True,secure=secure(),samesite='strict',max_age=300,path='/')
    return {'challenge_id':key,'options':json.loads(options)}

def consume(db,request,key,purpose,uid=None):
    row=db.query(ReactChallenge).filter_by(id=key).with_for_update().first()
    if not row or row.purpose!=purpose or row.user_id!=uid or row.expires_at<datetime.utcnow() or not secrets.compare_digest(row.binding_hash,digest(request.cookies.get('pruvs_webauthn',''))):
        raise ValueError('Passkey challenge expired. Please try again.')
    challenge=base64.b64decode(row.challenge);db.delete(row);db.commit();return challenge

@router.post('/auth/passkey/verify')
def passkey_login_verify(body:dict,request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'verify',30)
    user=passkeys.complete_passkey_authentication(db,challenge=consume(db,request,body.get('challenge_id'),'login'),browser_credential=body.get('credential',{}))
    return issue(db,user,request,response)

@router.post('/account/data-export')
def account_data_export(request:Request,identity=Depends(current),db=Depends(get_db)):
    """One-time authenticated snapshot; not a public file or cached download."""
    from app.react_app.data_export import snapshot
    limit(db,request,'account-data-export',5)
    return Response(content=json.dumps(snapshot(db,identity[0]),ensure_ascii=False,allow_nan=False),
        media_type='application/json; charset=utf-8',
        headers={'Cache-Control':'private, no-store, max-age=0',
                 'Pragma':'no-cache','X-Content-Type-Options':'nosniff'})

@router.get('/account/passkeys')
def list_passkeys(identity=Depends(current),db=Depends(get_db)):
    return [{'id':p.id,'name':p.device_name,'created_at':p.created_at,'last_used_at':p.last_used_at} for p in passkeys.list_user_passkeys(db,identity[0].id)]

@router.post('/account/passkeys/options')
def passkey_add_options(response:Response,identity=Depends(current),db=Depends(get_db)):
    challenge,options=passkeys.begin_passkey_registration(db,identity[0]);return store_challenge(db,challenge,options,'register',identity[0].id,response)

@router.post('/account/passkeys')
def passkey_add(body:dict,request:Request,identity=Depends(current),db=Depends(get_db)):
    passkeys.complete_passkey_registration(db,identity[0],challenge=consume(db,request,body.get('challenge_id'),'register',identity[0].id),browser_credential=body.get('credential',{}),device_name=str(body.get('name','Passkey'))[:120]);return {'ok':True}

@router.delete('/account/passkeys/{key_id}')
def passkey_delete(key_id:int,identity=Depends(current),db=Depends(get_db)):
    passkeys.delete_passkey(db,user_id=identity[0].id,passkey_id=key_id);return {'ok':True}

@router.patch('/account')
def update_account(body:dict,identity=Depends(current),db=Depends(get_db)):
    u=identity[0]
    if 'name' in body:accounts.update_profile_name(db,u,str(body['name'])[:255])
    if 'username' in body:update_username(db,u,str(body['username'])[:80])
    if 'preferred_language' in body:
        accounts.update_preferences(db,u,preferred_language=body['preferred_language'],notifications_opt_in=body.get('notifications_opt_in', u.notifications_opt_in) is True,marketing_opt_in=body.get('marketing_opt_in', u.marketing_opt_in) is True)
    return profile(u)

@router.put('/account/payment')
def payment_details(body:dict,identity=Depends(current),db=Depends(get_db)):
    fields=['recipient_name','iban','bank_name','bic','revolut_link','payment_note']
    return profile(accounts.update_payment_details(db,identity[0],**{k:str(body.get(k) or '')[:500] for k in fields}))

def payment_profile_data(row):
    return {key:getattr(row,key) for key in ('id','label','recipient_name','iban','bank_name','bic','revolut_link','payment_note')}


def default_payment_profile(db, user_id):
    """Oldest saved payment profile is the default; scoped to its owner.

    No migration or implicit consent to share is needed. Projects still require
    an explicit profile-sharing choice. Existing split snapshots remain intact.
    """
    from app.models.payment_profile import PaymentProfile
    return db.query(PaymentProfile).filter_by(user_id=user_id).order_by(PaymentProfile.id).first()

@router.get('/account/payment-profiles')
def payment_profiles(identity=Depends(current),db=Depends(get_db)):
    from app.models.payment_profile import PaymentProfile
    return [payment_profile_data(row) for row in db.query(PaymentProfile).filter_by(user_id=identity[0].id).order_by(PaymentProfile.id).all()]

@router.post('/account/payment-profiles')
@router.put('/account/payment-profiles/{profile_id}')
def save_payment_profile(body:dict,profile_id:int|None=None,identity=Depends(current),db=Depends(get_db)):
    from app.models.payment_profile import PaymentProfile
    uid=identity[0].id
    row=db.query(PaymentProfile).filter_by(id=profile_id,user_id=uid).first() if profile_id else PaymentProfile(user_id=uid)
    if profile_id and not row:raise HTTPException(404,'Payment profile not found.')
    if not profile_id and db.query(PaymentProfile).filter_by(user_id=uid).count()>=20:raise ValueError('Maximum 20 payment profiles.')
    limits={'label':100,'recipient_name':255,'iban':64,'bank_name':255,'bic':32,'revolut_link':500,'payment_note':255}
    for key,limit in limits.items():
        # The legacy payment reference was removed from the editor. Preserve any
        # existing value when editing a profile without that optional field.
        if key == 'payment_note' and key not in body:
            continue
        value=body.get(key,'')
        if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid payment profile field: '+key)
        setattr(row,key,value.strip())
    if not row.label or not row.recipient_name or not (row.iban or row.revolut_link):
        raise ValueError('Enter a label, recipient and bank account or payment link.')
    if row.iban and (not row.bank_name or not __import__('re').fullmatch(r'[A-Za-z0-9 ]{15,64}',row.iban)):
        raise ValueError('Enter a bank name and valid IBAN characters.')
    if row.revolut_link and not row.revolut_link.startswith('https://'):
        raise ValueError('Payment links must use HTTPS.')
    db.add(row);db.commit();db.refresh(row)
    return payment_profile_data(row)

@router.delete('/account/payment-profiles/{profile_id}')
def delete_payment_profile(profile_id:int,identity=Depends(current),db=Depends(get_db)):
    from app.models.payment_profile import PaymentProfile
    row=db.query(PaymentProfile).filter_by(id=profile_id,user_id=identity[0].id).first()
    if not row:raise HTTPException(404,'Payment profile not found.')
    db.delete(row);db.commit();return {'deleted':True}

@router.post('/account/password')
def password(body:dict,request:Request,response:Response,identity=Depends(current),db=Depends(get_db)):
    u=accounts.set_password(db,identity[0],body.get('new_password',''),body.get('current_password',''))
    revoke_user(db,u.id);db.commit();return issue(db,u,request,response)

@router.post('/account/contact')
def contact(body:dict,identity=Depends(current),db=Depends(get_db)):
    r=accounts.request_contact_change(db,identity[0],body.get('channel'),body.get('value',''));return {k:v for k,v in r.items() if k!='debug_otp'}

@router.post('/account/contact/confirm')
def contact_confirm(body:dict,request:Request,response:Response,identity=Depends(current),db=Depends(get_db)):
    u=accounts.confirm_contact_change(db,identity[0],body.get('channel'),body.get('value',''),body.get('code',''),challenge_id=body.get('challenge_id',''))
    revoke_user(db,u.id);db.commit();return issue(db,u,request,response)

@router.get('/account/delete/preview')
def delete_preview(response: Response,identity=Depends(current),db=Depends(get_db)):
    """User-scoped deletion impact preview; no secrets, personal records or mutations."""
    from app.services.account_deletion import inspect_account
    response.headers['Cache-Control'] = 'private, no-store, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    return inspect_account(db, identity[0])

@router.post('/account/delete/request')
def delete_request(identity=Depends(current),db=Depends(get_db)):
    # Check for unresolved external billing before sending a destructive OTP.
    from app.services.account_deletion import deletion_plan
    deletion_plan(db, identity[0])
    r=accounts.request_account_deletion_otp(db,identity[0]);return {k:v for k,v in r.items() if k!='debug_otp'}

@router.post('/account/delete/confirm')
def delete_confirm(body:dict,response:Response,identity=Depends(current),db=Depends(get_db)):
    u=identity[0]
    from app.services.account_deletion import deletion_plan
    deletion_plan(db,u)
    # OTP and current account authentication are mandatory. Receipt storage
    # must be deleted successfully before database deletion commits.
    onboarding.verify_code(db,destination_type='email',destination=u.email,
        code=body.get('code',''),purpose='account_delete',
        challenge_id=body.get('challenge_id',''),user_id=u.id)
    accounts.delete_user_completely(db,u)
    response.delete_cookie(COOKIE,path='/')
    response.delete_cookie(CSRF_COOKIE,path='/')
    return {'ok':True}

@router.get('/bill-management')
def bill_management(offset:int=Query(0,ge=0), view:str='active', status:str='all',
                    origin:str='all', merchant:str='', identity=Depends(current), db=Depends(get_db), page_size:int=20, layout:str="flat", group_key:str="", include_unsplit:bool=False):
    """Operational bills only. Authorize and page before calculating allocations."""
    from sqlalchemy import and_, func
    from app.models.history_visibility import HistoryVisibility
    from app.react_app.receipt_labels import receipt_labels
    if view not in ('active','archived','removed') or status not in ('all','open','settled') or origin not in ('all','mine','received'):
        raise HTTPException(422,'Invalid bill filter.')
    if not 1<=page_size<=20:
        raise HTTPException(422,'Invalid bill page size.')
    uid=identity[0].id
    S,P,H=SplitBillSession,SplitBillParticipant,HistoryVisibility
    joined=db.query(P.id).filter(P.session_id==S.id,P.user_id==uid,P.status=='joined').exists()
    query=(db.query(S,H.note).join(Case,Case.id==S.case_id)
           .outerjoin(H,and_(H.user_id==uid,H.kind=='bill',H.source_id==S.id))
           .filter(joined,func.coalesce(H.state,'active')==view))
    if status=='open':
        query=query.filter(S.status=='open')
    elif status=='settled':
        query=query.filter(S.status.in_(('settled','closed')))
    if origin=='mine':
        query=query.filter(S.owner_user_id==uid)
    elif origin=='received':
        query=query.filter(or_(S.owner_user_id!=uid,S.owner_user_id.is_(None)))
    search=merchant.strip().casefold()[:180]
    if layout == 'groups':
        from app.react_app.bill_library import merchants
        return merchants(db, query, uid, ' '.join(search.split()), offset, group_key, page_size,
                         pending=include_unsplit and status=='open' and view=='active' and origin!='received')
    if search:
        case_ids=[row[0] for row in query.with_entities(S.case_id).distinct().all()]
        matches=[]
        for start in range(0,len(case_ids),200):
            labels=receipt_labels(db,case_ids[start:start+200])
            matches.extend(cid for cid,label in labels.items() if search in label.casefold())
        if not matches:
            return {'bills':[],'count':0,'page_size':page_size}
        query=query.filter(S.case_id.in_(matches))
    count=query.count()
    page=query.order_by(S.created_at.desc().nullslast(),S.id.desc()).offset(offset).limit(page_size).all()
    labels=receipt_labels(db,[s.case_id for s,_ in page])
    if layout == 'compact':
        from app.react_app.bill_library import rows as compact_rows
        return dict(bills=compact_rows(db, [s for s, _ in page], uid, labels),count=count,page_size=page_size)
    rows=[]
    for session,note in page:
        details=bills.get_split_bill_session_summary(db,session,ensure_translations=False)
        own=next((p for p in details['participants'] if p.get('user_id')==uid),{})
        rows.append({'session_id':session.id,'case_id':session.case_id,'token':session.token,
                     'source_name':labels[session.case_id], 'created_at':session.created_at,
                     'status':'settled' if session.status in ('settled','closed') else session.status,
                     'role':'owner' if session.owner_user_id==uid else 'participant',
                     'currency':details['currency'],'bill_total':details['bill_total'],
                     'remaining_total':details['remaining_total'],'my_total':own.get('total',0),
                     'payment_status':own.get('payment_status','unpaid'),
                     'joined_participants_count':details['joined_participants_count'],
                     'expected_participants_count':session.expected_participants_count,
                     'history_note':note or ''})
    return {'bills':rows,'count':count,'page_size':page_size}


@router.get('/home-activity')
def home_activity(identity=Depends(current), db=Depends(get_db), compact:bool=False):
    """Bound Home to three open bills and three receipt previews."""
    from sqlalchemy import and_,func
    from app.models.history_visibility import HistoryVisibility
    uid=identity[0].id
    H=HistoryVisibility
    recent=(db.query(Case).outerjoin(H,and_(H.user_id==uid,H.kind=='receipt',H.source_id==Case.id))
            .filter(Case.user_id==uid,func.coalesce(H.state,'active')=='active')
            .order_by(Case.created_at.desc().nullslast(),Case.id.desc()).limit(3).all())
    if compact:
        from app.react_app.bill_library import previews
        active=bill_management(offset=0,status='open',identity=identity,db=db,page_size=3,layout='compact')
        return dict(receipts=list(previews(db,recent).values()),bills=active['bills'])
    previews=[]
    for case in recent:
        info=receipts.get_receipt_view(db,case.id,user_id=uid,ensure_translations=False)
        previews.append({key:info.get(key) for key in ('case_id','merchant_name','receipt_total','currency','status')})
        previews[-1].update(case_id=case.id,scan_date=case.created_at.isoformat() if case.created_at else None)
    active=bill_management(offset=0,status='open',identity=identity,db=db,page_size=3)
    return {'receipts':previews,'bills':active['bills']}


@router.get('/history')
def history(offset:int=Query(0,ge=0),view:str='active',split_status:str|None=None,group_id:str|None=None,identity=Depends(current),db=Depends(get_db),origin:str='all',merchant:str='',compact:bool=False):
    from app.models.history_visibility import HistoryVisibility
    from app.react_app.receipt_labels import receipt_labels
    if view not in ('active','archived','removed','all'):raise ValueError('Unknown history view.')
    if split_status not in (None,'open','settled'):raise ValueError('Unknown split status.')
    uid=identity[0].id
    states={(r.kind,r.source_id):r for r in db.query(HistoryVisibility).filter_by(user_id=uid).all()}
    def visibility(kind,source_id):
        row=states.get((kind,source_id))
        return row.state if row else 'active'
    def include(kind,source_id):
        state=visibility(kind,source_id)
        return state in ('active','archived') if view=='all' else state==view
    case_query=db.query(Case).filter_by(user_id=uid).order_by(Case.created_at.desc())
    selected=[c for c in case_query.all() if include('receipt',c.id)] if not split_status else []
    if compact:
        from app.react_app.bill_library import previews, rows
        S,P=SplitBillSession,SplitBillParticipant
        sessions=db.query(S).filter(db.query(P.id).filter(P.session_id==S.id,P.user_id==uid,
                    P.status=='joined').exists()).order_by(S.created_at.desc(),S.id.desc()).all()
        candidates=[dict(case_id=s.case_id,session_id=s.id,
                         status='settled' if s.status in ('closed','settled') else s.status) for s in sessions]
    else:
        candidates=bills.list_split_bill_sessions_for_user(db,uid,None)
    visible_bills=[b for b in candidates if include('bill',b['session_id']) and (not split_status or b['status']==split_status)]
    case_ids={c.id for c in selected}|{b['case_id'] for b in visible_bills}
    case_by_id={c.id:c for c in selected}
    missing=list(case_ids-set(case_by_id))
    # Read joined/shared bill cases in bounded batches, not db.get() per case.
    for index in range(0,len(missing),400):
        case_by_id.update({c.id:c for c in db.query(Case).filter(Case.id.in_(missing[index:index+400])).all()})
    # Filter BEFORE pagination so older receipts in selected groups remain accessible.
    if group_id is not None:
        if group_id=='ungrouped':
            owned={cid for cid in case_ids if cid in case_by_id and case_by_id[cid].user_id==uid}
            grouped={r.case_id for r in db.query(ReceiptGroupMembership.case_id)
                     .filter(ReceiptGroupMembership.case_id.in_(owned)).all()}
            case_ids=owned-grouped
        else:
            if not group_id.isascii() or not group_id.isdecimal():
                raise ValueError('Invalid receipt group filter.')
            from app.react_app.receipt_groups_v7140 import owned_group
            owned_group(db,uid,int(group_id))
            grouped={r.case_id for r in db.query(ReceiptGroupMembership.case_id)
                     .filter_by(group_id=int(group_id)).all()}
            case_ids=case_ids & grouped
        selected=[c for c in selected if c.id in case_ids]
        visible_bills=[b for b in visible_bills if b['case_id'] in case_ids]
    # Restrict only the already visible cases, before slicing the 30-row page.
    if origin not in ('all', 'mine', 'received'):
        raise HTTPException(422, 'Invalid receipt origin.')
    if origin != 'all':
        case_ids = {cid for cid in case_ids if cid in case_by_id
                    and (case_by_id[cid].user_id == uid) == (origin == 'mine')}
    query = merchant.strip().casefold()
    if query:
        matches = set()
        candidates = sorted(case_ids)
        for start in range(0, len(candidates), 200):
            labels = receipt_labels(db, candidates[start:start+200])
            matches.update(cid for cid, label in labels.items() if query in label.casefold())
        case_ids = matches
    selected = [c for c in selected if c.id in case_ids]
    visible_bills = [b for b in visible_bills if b['case_id'] in case_ids]
    ordered=sorted((cid for cid in case_ids if cid in case_by_id),
                   key=lambda cid:(case_by_id[cid].created_at or datetime.min,cid),reverse=True)
    page_ids=set(ordered[offset:offset+30])
    group_by_case={row.case_id:row.group_id for row in db.query(ReceiptGroupMembership)
                   .filter(ReceiptGroupMembership.case_id.in_(list(page_ids))).all()}
    cases=[c for c in selected if c.id in page_ids]
    if compact:
        cards=previews(db,cases)
    receipt_rows=[{**(cards[c.id] if compact else receipts.get_receipt_view(db,c.id,user_id=uid,ensure_translations=False)),
                   'history_state':visibility('receipt',c.id),
                   'history_note':states.get(('receipt',c.id)).note if ('receipt',c.id) in states else '',
                   'scan_date':c.created_at.isoformat() if c.created_at else None,
                   'group_id':group_by_case.get(c.id)} for c in cases]
    names=receipt_labels(db,{b['case_id'] for b in visible_bills if b['case_id'] in page_ids})
    page_bills=visible_bills
    if compact:
        allowed={b['session_id'] for b in visible_bills if b['case_id'] in page_ids}
        page_bills=rows(db,[s for s in sessions if s.id in allowed],uid,names)
    bill_rows=[{**b,'source_name':names[b['case_id']],
                'source_owned':case_by_id[b['case_id']].user_id==uid,
                'group_id':group_by_case.get(b['case_id']) if case_by_id[b['case_id']].user_id==uid else None,
                'scan_date':case_by_id[b['case_id']].created_at.isoformat() if case_by_id[b['case_id']].created_at else None,
                'history_state':visibility('bill',b['session_id']),
                'history_note':states.get(('bill',b['session_id'])).note if ('bill',b['session_id']) in states else ''}
               for b in page_bills if b['case_id'] in page_ids]
    return {'receipts':receipt_rows,'receipt_count':len(selected),'bills':bill_rows,
            'group_count':len(ordered),'group_order':ordered[offset:offset+30],
            'bill_counts':{'open':sum(b['status']=='open' for b in visible_bills),
                                               'settled':sum(b['status']=='settled' for b in visible_bills)}}

@router.post('/receipts/upload', dependencies=[Depends(wait_for_scan_slot)])
def upload(request:Request,file:UploadFile=File(...),identity=Depends(current),db=Depends(get_db),review:str|None=Form(None),
           admin_location:Annotated[str|None,Form()]=None):
    try:
        location=parse_location(admin_location)
    except ValueError:
        raise HTTPException(422,'Invalid receipt coordinates.') from None
    from app.react_app.commerce import account_plan
    from app.react_app.plan_catalog import plan_catalog
    from app.react_app.usage import reserve, finish
    from app.reliability import ocr_capacity, OCRBusy
    uid=identity[0].id
    # Validate folder ownership before OCR and before consuming credits.
    raw_group=request.headers.get('X-Pruvs-Group-ID','').strip()
    group_id=None
    if raw_group:
        if not raw_group.isascii() or not raw_group.isdecimal():
            raise ValueError('Invalid receipt group.')
        group_id=int(raw_group)
        from app.react_app.receipt_groups_v7140 import owned_group
        owned_group(db,uid,group_id)
    plan=account_plan(db,uid)
    from app.services.receipt_storage import ready
    if plan!='free' and not ready():
        raise HTTPException(503,'Paid receipt cloud storage is not configured. Please contact Pruvs support.')
    admitted=False
    try:
        # Admission precedes the in-memory file copy and credit reservation. 503 does
        # not consume credits or allocate a second full in-memory receipt copy.
        with ocr_capacity.admit():
            admitted=True
            data=file.file.read(MAX_FILE_SIZE_BYTES+1)
            if len(data)>MAX_FILE_SIZE_BYTES:raise HTTPException(413,'Maximum upload size is 10 MB.')
            token=reserve(uid,'ocr',plan_catalog(db),plan,
                          use_credits=request.headers.get('X-Pruvs-Use-Credits','false').lower()=='true')
            try:
                from app.workload_limits import ocr
                result=ocr.call(receipts.create_standalone_receipt_case,db,file_bytes=data,original_filename=file.filename or 'receipt.jpg',mime_type=file.content_type,user_id=uid,deduplicate=True,storage_plan=plan,review=review,**({"admin_location":location} if location else {}))
            except HTTPException as exc:
                finish(token,False)
                detail=exc.detail if isinstance(exc.detail,dict) else {}
                if exc.status_code==422 and detail.get('code')=='receipt_review' and detail.get('review'):
                    import logging
                    supported=request.headers.get('X-Pruvs-Receipt-Review')=='1'
                    logging.getLogger('pruvs.operations').warning(
                        'receipt_review offered client=%s', 'guided' if supported else 'legacy')
                    if supported:
                        # An editable draft has no saved case. Older clients expect a case_id on 2xx.
                        return {'status':'review_required','review':detail['review']}
                raise
            except Exception:
                finish(token,False)
                raise
            success=not result.get('duplicate',False) and getattr(result['case'],'status','') not in ('processing_failed','failed')
            finish(token,success)
            if group_id is not None:
                from app.react_app.receipt_groups_v7140 import assign_group
                # Reuses the authenticated owner and verifies the resulting case.
                assign_group(group_id,result['case'].id,identity,db)
            return {'case_id':result['case'].id,'duplicate':result.get('duplicate',False),'restored_original':result.get('restored_original',False)}
    except OCRBusy as exc:
        from app.receipt_upload_guard import BUSY_HEADERS
        # The client may retry only if admission failed before reserving credits.
        raise HTTPException(503,str(exc),headers={'Retry-After':'10'} if admitted else BUSY_HEADERS) from exc

def owned_case(db,case_id,uid):
    c=db.get(Case,case_id)
    if not c or c.user_id!=uid:raise HTTPException(404,'Receipt not found.')
    return c

@router.get('/receipts/{case_id}')
def receipt(case_id:int,identity=Depends(current),db=Depends(get_db)):
    case=owned_case(db,case_id,identity[0].id)
    result=receipts.get_receipt_view(db,case_id,user_id=identity[0].id)
    group=db.get(ReceiptGroupMembership,case_id)
    result['group_id']=group.group_id if group else None
    result['scan_date']=case.created_at.isoformat() if case.created_at else None
    result['has_split']=db.query(SplitBillSession).filter_by(case_id=case_id).first() is not None
    active=db.query(SplitBillSession).filter_by(case_id=case_id,status='open').order_by(SplitBillSession.created_at.desc()).first()
    result['active_split']={'token':active.token,'session_id':active.id,'status':active.status} if active else None
    doc=db.query(Document).filter_by(case_id=case_id).order_by(Document.id.desc()).first()
    from app.services.receipt_storage import is_cloud
    result['original_available']=is_cloud(doc) or resolve_document_path(doc) is not None
    result['storage_mode']='local' if str(getattr(doc,'path','')).startswith('local://') else 'cloud' if is_cloud(doc) else 'legacy'
    return result

@router.get('/receipts/{case_id}/original')
def original(case_id:int,identity=Depends(current),db=Depends(get_db)):
    owned_case(db,case_id,identity[0].id)
    doc=db.query(Document).filter_by(case_id=case_id).order_by(Document.id.desc()).first()
    from app.services.receipt_storage import is_cloud, read_paid
    if is_cloud(doc):
        from urllib.parse import quote
        return Response(content=read_paid(doc, user_id=identity[0].id, case_id=case_id),media_type=doc.mime_type or 'application/octet-stream',
                        headers={'Cache-Control':'no-store','Content-Disposition':"attachment; filename*=UTF-8''"+quote(doc.original_filename or 'receipt')})
    path=resolve_document_path(doc)
    if path is None:raise HTTPException(404,'Original is stored on the device where it was scanned. Open Pruvs on that device to view it.')
    return FileResponse(path,filename=doc.original_filename or 'receipt',media_type=doc.mime_type or 'application/octet-stream',headers={'Cache-Control':'no-store'})

@router.post('/receipts/{case_id}/original/restore')
def restore_original(case_id:int,file:UploadFile=File(...),identity=Depends(current),db=Depends(get_db)):
    case=owned_case(db,case_id,identity[0].id)
    doc=db.query(Document).filter_by(case_id=case_id).order_by(Document.id.desc()).first()
    from app.services.receipt_storage import is_cloud,ready,finalize_original
    if str(getattr(doc,'path','')).startswith('local://'):
        raise HTTPException(409,'Free plan receipts are kept on the original device, not on Pruvs servers.')
    if is_cloud(doc) or resolve_document_path(doc):raise HTTPException(409,'This receipt already has a downloadable original.')
    if account_plan(db,identity[0].id)!='free' and not ready():
        raise HTTPException(503,'Cloud storage is not configured.')
    data=file.file.read(MAX_FILE_SIZE_BYTES+1)
    if len(data)>MAX_FILE_SIZE_BYTES:raise HTTPException(413,'Maximum upload size is 10 MB.')
    saved=db.query(ReceiptFingerprint).filter_by(case_id=case_id,user_id=identity[0].id).first()
    if saved:
        sha,image_signature=fingerprint(data)
        if saved.sha256!=sha and not same_image(saved.image_signature,image_signature):
            raise HTTPException(422,'This file does not match the saved receipt. Choose the original receipt or a photo of it.')
    try:
        restored=restore_missing_original(db,case,doc,data,file.filename or 'receipt.jpg',file.content_type)
        if account_plan(db,identity[0].id)!='free':finalize_original(db,case,restored,identity[0].id,'plus')
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    return {'case_id':case_id,'restored':True}

@router.delete('/receipts/{case_id}')
def delete_receipt(case_id:int,identity=Depends(current),db=Depends(get_db)):
    from app.services.receipt_cleanup import delete_case
    owned_case(db,case_id,identity[0].id)
    delete_case(db,case_id,strict=True)
    return {'deleted':True,'case_id':case_id}

@router.put('/receipts/{case_id}/currency')
def currency(case_id:int,body:dict,identity=Depends(current),db=Depends(get_db)):
    from app.services.receipt_currency_service import set_receipt_currency
    return {'currency':set_receipt_currency(db,case_id,identity[0].id,body.get('currency',''))}

@router.post('/receipts/{case_id}/split')
def create_split(case_id:int,body:dict,identity=Depends(current),db=Depends(get_db)):
    owned_case(db,case_id,identity[0].id)
    session=bills.create_split_bill_session(db,case_id,identity[0].id,int(body.get('people',2)))
    return {'token':session.token}

def member(db,token,uid,owner=False,lock=False):
    from app.react_app.security_rules import require_bill_access
    return require_bill_access(db,token,uid,owner=owner,lock=lock)

def summary(db,s,uid):
    from app.react_app.receipt_labels import receipt_label
    result=bills.get_split_bill_session_summary(db,s,ensure_translations=False)
    from app.react_app.split_v7140 import annotate_summary
    annotate_summary(db,s,result)
    result['source_name']=receipt_label(db,s.case_id)
    result['my_participant_id']=next(p['participant_id'] for p in result['participants'] if p['user_id']==uid)
    settings=json.loads(s.fx_settings_json) if s.fx_settings_json else None
    result['currency_reference']=settings
    if settings:
        from decimal import Decimal,ROUND_HALF_UP
        for participant in result['participants']:
            participant['reference_total']=str((Decimal(str(participant['total']))*Decimal(settings['rate'])).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))
    if s.owner_user_id!=uid:
        for p in result['participants']:
            if p['user_id']!=uid:p.pop('phone_number',None)
    return result

@router.put('/bills/{token}/currency-reference')
def set_bill_currency_reference(token:str,body:dict,identity=Depends(current),db=Depends(get_db)):
    s,_=member(db,token,identity[0].id,owner=True,lock=True)
    from app.services.reference_fx import reference_quote
    target=str(body.get('target') or '').upper()
    from app.services.receipt_currency_service import CURRENCY_OPTIONS
    if target not in CURRENCY_OPTIONS:raise ValueError('Choose a currency from the list.')
    selected=reference_quote('1',s.currency,target,str(body.get('provider') or 'bnr'),body.get('manual_rate'))
    s.fx_settings_json=json.dumps({key:selected[key] for key in ('base','target','rate','date','provider','manual','source','source_url')})
    db.commit()
    return summary(db,s,identity[0].id)

def require_shareable_bill(db,s):
    from app.react_app.bill_projects_v7141 import project_source_removed
    if not s or not db.get(Case,s.case_id) or project_source_removed(db,s.owner_user_id,'split',s.id,s.case_id):
        raise HTTPException(404,'This receipt or bill was removed. Restore it before sharing.')


@router.get('/bills/{token}/invite')
def invitation(token:str,identity=Depends(current),db=Depends(get_db)):
    from app.react_app.receipt_labels import receipt_label
    s=bills.get_split_bill_session_by_token(db,token)
    if not s:raise HTTPException(404,'Invitation not found.')
    require_shareable_bill(db,s)
    mine=db.query(SplitBillParticipant).filter_by(session_id=s.id,user_id=identity[0].id,status='joined').first()
    # A revoked participant must not use the public invite preview to see bill metadata.
    revoked=db.query(SplitBillParticipant).filter(
        SplitBillParticipant.session_id==s.id, SplitBillParticipant.user_id==identity[0].id,
        SplitBillParticipant.status.in_(('removed','revoked','blocked'))).first()
    if revoked and not mine:raise HTTPException(404,'Invitation not found.')
    # An expired bearer invitation must not disclose receipt/owner metadata to new accounts.
    from app.react_app.security_rules import invitation_is_current
    if not mine and not invitation_is_current(s):
        raise HTTPException(404,'Invitation not found.')
    owner=db.get(User,s.owner_user_id)
    return {'token':token,'owner':owner.name if owner else 'Pruvs user','source_name':receipt_label(db,s.case_id),
            'status':s.status,'joined':bool(mine),'is_owner':s.owner_user_id==identity[0].id,
            'invitation_current':invitation_is_current(s)}

@router.post('/bills/{token}/invite/renew')
def renew_bill_invitation(token:str,identity=Depends(current),db=Depends(get_db)):
    # Explicit owner action only. Keep the existing bill token and membership;
    # do not change allocations or reinstate removed participants.
    s,_=member(db,token,identity[0].id,owner=True,lock=True)
    require_shareable_bill(db,s)
    if s.status!='open':raise HTTPException(409,'Only an open bill invitation can be renewed.')
    from app.react_app.security_rules import invitation_is_current
    if not invitation_is_current(s):
        s.expires_at=datetime.utcnow()+timedelta(days=7)
        db.commit()
    return {'invitation_current':True}

@router.post('/bills/{token}/join')
def join(token:str,identity=Depends(current),db=Depends(get_db)):
    s=db.query(SplitBillSession).filter_by(token=token).with_for_update().first()
    from app.react_app.security_rules import invitation_is_current
    if not invitation_is_current(s):
        raise HTTPException(404,'Invitation not found.')
    require_shareable_bill(db,s)
    if s.owner_user_id==identity[0].id:raise ValueError('The owner is already part of this bill.')
    bills.join_split_bill_session_as_user(db,s,identity[0])
    from app.react_app.commerce import new_referral
    new_referral(db,s,identity[0])
    return summary(db,s,identity[0].id)

@router.get('/bills/{token}')
def bill(token:str,identity=Depends(current),db=Depends(get_db)):
    s,p=member(db,token,identity[0].id);return summary(db,s,identity[0].id)

@router.put('/bills/{token}/selection')
def selection(token:str,body:dict,identity=Depends(current),db=Depends(get_db)):
    s,p=member(db,token,identity[0].id,lock=True)
    from app.react_app.split_v7140 import state_for,check_revision
    state=state_for(db,s.id)
    if state and state.mode=='equal':
        raise HTTPException(409,'Switch back to item selection before editing quantities.')
    if 'expected_revision' in body:
        check_revision(state,body['expected_revision'])
    quantities={int(k):float(v) for k,v in body.get('quantities',{}).items()}
    if len(quantities)>500 or any(not math.isfinite(v) or v<0 for v in quantities.values()):raise ValueError('Invalid item quantities.')
    bills.save_participant_selection(db,s,p.id,selected_quantities=quantities)
    from app.react_app.commerce import qualify_referral
    qualify_referral(db,s,identity[0],quantities)
    return summary(db,s,identity[0].id)


@router.post('/bills/{token}/selection/complete')
def complete_bill_selection(token:str,identity=Depends(current),db=Depends(get_db)):
    # Actor identity comes from the authenticated session; never accept a
    # client-supplied participant id or owner assertion.
    uid=identity[0].id
    s,p=member(db,token,uid,lock=True)
    bills.confirm_participant_selection(db,s,p.id,uid)
    return summary(db,s,uid)


@router.post('/bills/{token}/action/{action}')
def bill_action(token:str,action:str,body:dict,identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id;s,p=member(db,token,uid,owner=action not in ('payment', 'withdraw_payment'),lock=True)
    if action=='settle':
        from app.models.payment_profile import PaymentProfile
        selected=body.get('payment_profile_id')
        if selected is not None:
            if type(selected) is not int:raise ValueError('Choose a payment profile.')
            row=db.query(PaymentProfile).filter_by(id=selected,user_id=uid).first()
            if not row:raise ValueError('Choose one of your saved payment profiles.')
        else:
            row=default_payment_profile(db,uid)
        if not row:
            raise HTTPException(409,'Add a receiving payment profile in Account before closing the bill.')
        details=payment_profile_data(row)
        details['payment_link']=details.pop('revolut_link')
        s.payment_details_json=json.dumps(details)
        bills.close_split_bill_session(db,s,uid)
    elif action=='reopen':bills.reopen_split_bill_session(db,s,uid)
    elif action=='tip':
        value=float(body.get('value',0))
        if not math.isfinite(value) or not 0<=value<=1000000:raise ValueError('Invalid tip amount.')
        bills.update_session_tip(db,s,uid,str(body.get('mode','none')),value)
    elif action=='people':
        from app.react_app.split_v7140 import state_for
        state=state_for(db,s.id)
        if state and state.mode=='equal':
            raise HTTPException(409,'Switch back to item selection before changing participants.')
        bills.update_expected_participants_count(db,s,uid,int(body.get('people',2)))
    elif action=='remind':
        if int(body.get('participant_id',0))==p.id:raise ValueError('Reminders are for other participants.')
        bills.send_participant_reminder(db,s,uid,int(body.get('participant_id',0)),str(body.get('message','Please complete your Pruvs bill payment.'))[:500])
    elif action=='payment':bills.record_participant_payment_status(db,s,p.id,str(body.get('method','bank_transfer')),paid=body.get('paid') is True)
    elif action=='withdraw_payment':
        from app.react_app.payment_confirmation import withdraw
        withdraw(db,s,p.id,uid)
    elif action in ('confirm_receipt','reverse_receipt'):
        from app.react_app.payment_confirmation import acknowledge
        if type(body.get('participant_id')) is not int:
            raise ValueError('Choose a participant to confirm.')
        acknowledge(db,s,body['participant_id'],uid,reverse=action=='reverse_receipt')
    else:raise HTTPException(404,'Unknown bill action.')
    return summary(db,s,uid)


@router.post('/bills/{token}/allocation/{operation}')
def allocation_action(token:str,operation:str,body:dict,identity=Depends(current),db=Depends(get_db)):
    if os.getenv('PRUVS_CORE_V7140_ENABLED','false').lower()!='true':
        raise HTTPException(404,'This staging feature is not enabled.')
    s,_=member(db,token,identity[0].id,owner=True,lock=True)
    from app.react_app import split_v7140 as allocation
    expected=body.get('expected_revision')
    if operation=='equal':allocation.set_equal_mode(db,s,identity[0].id,expected)
    elif operation=='items':allocation.restore_item_mode(db,s,identity[0].id,expected)
    elif operation=='assign-all':
        target=body.get('participant_id')
        if type(target) is not int:raise ValueError('Select a participant.')
        allocation.assign_all_to_participant(db,s,identity[0].id,target,expected)
    elif operation in ('share','unshare'):
        item_id=body.get('item_id')
        if type(item_id) is not int:raise ValueError('Choose an item from this bill.')
        if operation=='share':
            ids=body.get('participant_ids')
            if not isinstance(ids,list) or any(type(i) is not int for i in ids):
                raise ValueError('Select joined participants.')
            allocation.share_item(db,s,identity[0].id,item_id,ids,expected)
        else:allocation.unshare_item(db,s,identity[0].id,item_id,expected)
    else:raise HTTPException(404,'Unknown allocation action.')
    return summary(db,s,identity[0].id)

@router.delete('/bills/{token}/participants/{participant_id}')
def remove_bill_participant(token:str,participant_id:int,identity=Depends(current),db=Depends(get_db)):
    # Lock the bill; authorization is based on the signed-in account, not a
    # participant id in the request or a copied invitation token.
    uid=identity[0].id
    s,_=member(db,token,uid,owner=True,lock=True)
    from app.react_app.split_v7140 import state_for
    state=state_for(db,s.id)
    if state and state.mode=='equal':
        raise HTTPException(409,'Switch back to item selection before removing participants.')
    from app.react_app.participant_removal import remove_participant
    remove_participant(db,s,uid,participant_id)
    return summary(db,s,uid)

@router.get('/bills/{token}/chat')
def bill_chat(token:str,identity=Depends(current),db=Depends(get_db)):
    from app.models.bill_chat_v7201 import BillChatMessage
    s,_=member(db,token,identity[0].id)
    rows=db.query(BillChatMessage).filter_by(session_id=s.id).order_by(BillChatMessage.id.desc()).limit(80).all()
    ids={row.user_id for row in rows}
    names={u.id:u.name for u in db.query(User).filter(User.id.in_(ids)).all()} if ids else {}
    return {'messages':[{'id':row.id,'user_id':row.user_id,'sender':names.get(row.user_id) or 'Pruvs',
                         'text':row.body,'created_at':row.created_at.isoformat()+'Z'} for row in reversed(rows)]}


@router.post('/bills/{token}/chat')
def send_bill_chat(token:str,body:dict,request:Request,identity=Depends(current),db=Depends(get_db)):
    from app.models.bill_chat_v7201 import BillChatMessage
    from app.services.push_service import enqueue,is_romanian
    from app.react_app.receipt_labels import receipt_label
    uid=identity[0].id
    member(db,token,uid)
    content=body.get('text')
    if not isinstance(content,str) or not 1<=len(content.strip())<=1200:
        raise HTTPException(422,'Message must contain 1–1200 characters.')
    limit(db,request,'bill-chat',30)
    # The rate limiter commits; take the membership lock afterwards.
    s,_=member(db,token,uid,lock=True)
    recent=db.query(BillChatMessage).filter_by(session_id=s.id,user_id=uid).order_by(BillChatMessage.id.desc()).first()
    if recent and (datetime.utcnow()-recent.created_at).total_seconds()<2:
        raise HTTPException(429,'Please slow down before posting again.')
    message=BillChatMessage(session_id=s.id,user_id=uid,body=content.strip())
    db.add(message);db.flush()
    recipients=db.query(User).join(SplitBillParticipant,SplitBillParticipant.user_id==User.id).filter(
        SplitBillParticipant.session_id==s.id,SplitBillParticipant.status=='joined',
        User.id!=uid,User.status=='active').all()
    label=receipt_label(db,s.case_id)
    sender=identity[0].name or 'Pruvs'
    for recipient in recipients:
        ro=is_romanian(recipient)
        title=('Mesaj nou · ' if ro else 'New message · ')+label
        notice=(f'{sender} a trimis un mesaj în nota de plată.' if ro else f'{sender} sent a message in the bill.')
        enqueue(db,recipient.id,'bill_chat',title,notice,f'/bill/{s.token}')
    db.commit()
    return {'id':message.id,'sent':True}


@router.get('/bills/{token}/payment-history')
def bill_payment_history(token:str,identity=Depends(current),db=Depends(get_db)):
    s,_=member(db,token,identity[0].id)
    from app.react_app.payment_confirmation import history
    return {'events':history(db,s)}

@router.post('/device/subscribe')
def device_subscribe(body:dict,identity=Depends(current),db=Depends(get_db)):
    from app.services import push_service as push
    from app.models.push_notification import PushGrant
    if not push.enabled():raise HTTPException(503,'Device notifications are not configured yet.')
    grant=db.get(PushGrant,identity[1].token_hash)
    if not grant or not grant.active:raise HTTPException(401,'Sign in again to enable notifications.')
    subscription=push.validate_subscription(body.get('subscription'))
    identity[0].notifications_opt_in=True
    device=push.register_device(db,grant,subscription,str(body.get('label','Browser'))[:120])
    return {'device_id':device.id}

@router.get('/notifications/{event_id}/target')
def notification_target(event_id:str,identity=Depends(current),db=Depends(get_db)):
    from app.react_app.inbox import event_destination,mark,KINDS
    e=db.get(PushEvent,event_id);uid=identity[0].id
    if not e or e.user_id!=uid:raise HTTPException(404,'This notification is not available in your Inbox.')
    target='/inbox';message=None
    if e.kind in KINDS:
        target=event_destination(db,uid,e) or '/inbox'
        mark(db,uid,e)
        if target=='/inbox':message='Message marked read. This bill is no longer available to your account.'
    elif e.url.startswith('/receipt/'):
        try:
            cid=int(e.url.split('/')[2]);owned_case(db,cid,uid);target=f'/receipt/{cid}'
        except (ValueError,HTTPException):target='/history'
    e.read_at=datetime.utcnow();db.commit();return {'url':target,'message':message}

@router.get('/legal/{kind}')
def legal(kind:str,lang:str='en'):
    from app import legal_content as content
    if kind not in ('terms','privacy'):raise HTTPException(404,'Not found')
    prefix=kind.upper();suffix='_RO' if lang=='ro' else ''
    return {'title':getattr(content,prefix+'_TITLE'+suffix),'version':getattr(content,prefix+'_VERSION'),'sections':getattr(content,prefix+'_SECTIONS'+suffix)}
