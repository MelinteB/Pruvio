"""Feature-gated, separate administrator portal for Issue #81.

All new endpoints authenticate the independent admin audience. Existing legacy
admin APIs remain unchanged until migration/compatibility work is complete.
Billing views in this increment are intentionally read-only.
"""
import json
import os
import secrets
from datetime import timezone
from pathlib import Path
from urllib.request import Request as URLRequest, urlopen

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Staff
from .security import verify_password
from .login_security import consume_attempts, _DUMMY_HASH
from .merchant_enrollment import MerchantSignup
from .platform_admin_policy import PolicyDenied
from .platform_admin_sessions import start_challenge, finish_challenge, read_session
from .platform_admin_store import (authorize, grant_platform_role, revoke_platform_role,
    create_script_revision, publish_script_revision)
from .campaign_ai_profiles_v0727 import DEFAULT_CAMPAIGN_SCRIPT

router = APIRouter(prefix='/business-admin', tags=['Platform administrator'])
ASSETS = Path(__file__).with_name('platform_admin_ui')


def enabled():
    if os.getenv('PRUVS_BUSINESS_ADMIN_V2_ENABLED', '').lower() != 'true':
        raise HTTPException(404, 'Not found')


def key():
    import hashlib
    import hmac
    return hmac.new(get_settings().business_jwt_secret.encode(),
                    b'pruvs-business-admin-v2', hashlib.sha256).hexdigest()


def bootstrap():
    return dict(bootstrap_email=os.getenv('PRUVS_PROD_ADMIN_EMAIL', ''),
                bootstrap_enabled=os.getenv('PRUVS_ADMIN_V2_BOOTSTRAP_ENABLED', '').lower() == 'true')


def send_code(email, code, challenge):
    sender = os.getenv('RESEND_FROM_EMAIL')
    secret = os.getenv('RESEND_API_KEY')
    if not sender or not secret:
        raise HTTPException(503, 'Administrator verification email not configured')
    body = dict(to=[email], subject='Pruvs platform administrator verification',
                text='Your administrator sign-in code is '+code+'. It expires in five minutes. Do not share it.')
    body['from'] = sender
    req = URLRequest('https://api.resend.com/emails', data=json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json',
                 'Idempotency-Key':'admin-v2-'+challenge,'User-Agent':'PruvsAdmin/1'}, method='POST')
    try:
        with urlopen(req, timeout=12) as res:
            if not 200 <= res.status < 300:
                raise RuntimeError('Email failed')
    except (OSError, RuntimeError):
        raise HTTPException(503, 'Administrator verification email unavailable') from None


def current_admin(request: Request, db: Session = Depends(get_db)):
    enabled()
    token = request.headers.get('authorization','')
    if not token.startswith('Bearer '):
        raise HTTPException(401, 'Administrator sign-in required')
    try:
        return read_session(db, token[7:], key())
    except PolicyDenied:
        raise HTTPException(401, 'Invalid or expired administrator session') from None


def policy_call(db, fn, *args, **kwargs):
    try:
        value = fn(db, *args, **kwargs)
        db.commit()
        return value
    except PolicyDenied as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from None


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class Verify(BaseModel):
    challenge: str = Field(min_length=20, max_length=64)
    code: str = Field(pattern=r'^[0-9]{8}$')


class RoleChange(BaseModel):
    confirm: str = Field(min_length=1, max_length=36)


class ScriptDraft(BaseModel):
    language: str = Field(pattern='^(en|ro)$')
    script: str = Field(min_length=1,max_length=4000)


class ScriptPublication(BaseModel):
    language: str = Field(pattern='^(en|ro)$')
    version: str = Field(min_length=36,max_length=36)
    confirm: bool


@router.post('/api/login')
def login(payload: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    enabled()
    response.headers['Cache-Control'] = 'no-store'
    email = payload.email.strip().lower()
    consume_attempts(db, email, request.client.host if request.client else 'unknown')
    staff = db.scalar(select(Staff).where(Staff.email == email))
    if not verify_password(payload.password, staff.password_hash if staff else _DUMMY_HASH) or not staff:
        raise HTTPException(401, 'Invalid administrator credentials')
    try:
        challenge, code = start_challenge(db, staff, key(), **bootstrap())
    except PolicyDenied:
        db.rollback()
        raise HTTPException(401, 'Invalid administrator credentials') from None
    try:
        send_code(staff.email, code, challenge)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {'challenge': challenge, 'expires_in': 300}


@router.post('/api/verify')
def verify(payload: Verify, response: Response, db: Session = Depends(get_db)):
    enabled()
    response.headers['Cache-Control'] = 'no-store'
    token = finish_challenge(db, payload.challenge, payload.code, key(), **bootstrap())
    db.commit()
    if not token:
        raise HTTPException(401, 'Invalid or expired verification code')
    return {'access_token': token, 'expires_in': 900}


@router.get('/api/me')
def me(actor=Depends(current_admin)):
    return {'id': actor.staff_id, 'role': 'platform_admin'}


@router.get('/api/users')
def users(q: str = '', actor=Depends(current_admin), db: Session = Depends(get_db)):
    q = q.strip().lower()[:100]
    rows = db.execute(text('SELECT s.id,s.email,s.role,s.active,m.name AS merchant_name,'
                           'g.revoked_at,g.verified_email,g.staff_id AS grant_id '
                           'FROM merchant_staff s JOIN merchants m ON m.id=s.merchant_id '
                           'LEFT JOIN platform_admin_grants g ON g.staff_id=s.id '
                           'WHERE :q=\'\' OR strpos(lower(s.email),:q)>0 OR strpos(lower(m.name),:q)>0 '
                           'ORDER BY lower(s.email),s.id LIMIT 200'), {'q':q}).mappings().all()
    return [{'id':r['id'],'email':r['email'],'merchant':r['merchant_name'],
             'merchant_role':r['role'],'active':bool(r['active']),
             'platform_admin':bool(r['grant_id'] and not r['revoked_at'] and r['active']
                  and r['email'].strip().lower()==r['verified_email'])} for r in rows]


@router.post('/api/users/{staff_id}/grant')
def grant(staff_id: str, body: RoleChange, actor=Depends(current_admin), db: Session=Depends(get_db)):
    if body.confirm != staff_id:
        raise HTTPException(422,'Confirm the account ID')
    member = db.get(Staff,staff_id)
    if not member:
        raise HTTPException(404,'Account not found')
    proof = db.scalar(select(MerchantSignup.email_verified_at).where(
        MerchantSignup.merchant_id==member.merchant_id, MerchantSignup.owner_email==member.email,
        MerchantSignup.email_verified_at.is_not(None)).order_by(MerchantSignup.email_verified_at.desc()).limit(1))
    if not proof:
        raise HTTPException(409,'Verified email ownership required before granting the role')
    if proof.tzinfo is None:
        proof=proof.replace(tzinfo=timezone.utc)
    return {'changed':policy_call(db,grant_platform_role,actor,staff_id,
                verified_email=member.email,verified_at=proof)}


@router.post('/api/users/{staff_id}/revoke')
def revoke(staff_id: str, body: RoleChange, actor=Depends(current_admin), db: Session=Depends(get_db)):
    if body.confirm != staff_id:
        raise HTTPException(422,'Confirm the account ID')
    return {'changed':policy_call(db,revoke_platform_role,actor,staff_id)}


@router.get('/api/ai-scripts')
def scripts(actor=Depends(current_admin), db: Session=Depends(get_db)):
    rows=db.execute(text('SELECT v.id,v.language,v.script,v.created_at,'
                         'CASE WHEN p.version_id=v.id THEN TRUE ELSE FALSE END AS published '
                         'FROM platform_ai_script_versions v LEFT JOIN platform_ai_script_publications p '
                         'ON p.language=v.language ORDER BY v.created_at DESC LIMIT 100')).mappings()
    return {'default':DEFAULT_CAMPAIGN_SCRIPT,'versions':[dict(x) for x in rows]}


@router.post('/api/ai-scripts')
def draft(body: ScriptDraft, actor=Depends(current_admin), db: Session=Depends(get_db)):
    return {'version':policy_call(db,create_script_revision,actor,body.language,body.script)}


@router.post('/api/ai-scripts/publish')
def publish(body: ScriptPublication, actor=Depends(current_admin), db: Session=Depends(get_db)):
    if not body.confirm:
        raise HTTPException(422,'Explicit publication confirmation required')
    policy_call(db,publish_script_revision,actor,body.language,body.version)
    return {'published':True}


@router.get('/api/billing')
def billing(actor=Depends(current_admin), db: Session=Depends(get_db)):
    from app.db.database import SessionLocal
    from app.react_app.plan_catalog import plan_catalog
    from app.react_app.billing import live_mode
    from .billing import catalog, sandbox
    with SessionLocal() as core:
        core_plans=plan_catalog(core)
    return {'core': {'mode':'live' if live_mode() else 'test','plans':core_plans},
            'business':{'mode':'test' if sandbox() else 'unavailable','plans':catalog(db)},
            'read_only':True}


@router.get('/api/audit')
def audit(actor=Depends(current_admin), db: Session=Depends(get_db)):
    return [dict(x) for x in db.execute(text('SELECT id,actor_staff_id,action,target_id,created_at '
                           'FROM platform_admin_audit ORDER BY created_at DESC LIMIT 200')).mappings()]


HEADERS={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
         'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
         'Referrer-Policy':'no-referrer'}


@router.get('', include_in_schema=False)
@router.get('/', include_in_schema=False)
@router.get('/login', include_in_schema=False)
def page():
    enabled()
    return FileResponse(ASSETS/'index.html', headers=HEADERS)


@router.get('/assets/admin.js', include_in_schema=False)
def script():
    enabled()
    return FileResponse(ASSETS/'admin.js', media_type='application/javascript',headers=HEADERS)


@router.get('/assets/admin.css', include_in_schema=False)
def stylesheet():
    enabled()
    return FileResponse(ASSETS/'admin.css', media_type='text/css',headers=HEADERS)
