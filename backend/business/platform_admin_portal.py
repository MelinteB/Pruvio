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
    create_script_revision, publish_script_revision, _lock, _audit, current_grant, _active_admin_ids)
from .platform_admin_policy import require_admin_retained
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
    stage = os.getenv('PRUVS_PLATFORM_COMBINED_STAGING', '').lower() == 'true'
    email_var = 'PRUVS_STAGING_ADMIN_EMAIL' if stage else 'PRUVS_PROD_ADMIN_EMAIL'
    return dict(bootstrap_email=os.getenv(email_var, ''),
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


def current_admin(request: Request, response: Response, db: Session = Depends(get_db)):
    enabled()
    response.headers['Cache-Control'] = 'no-store'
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
    find = 'instr' if db.get_bind().dialect.name == 'sqlite' else 'strpos'
    rows = db.execute(text('SELECT s.id,s.email,s.role,s.active,m.name AS merchant_name,'
                           'g.revoked_at,g.verified_email,g.staff_id AS grant_id '
                           'FROM merchant_staff s JOIN merchants m ON m.id=s.merchant_id '
                           'LEFT JOIN platform_admin_grants g ON g.staff_id=s.id '
                           f'WHERE :q=\'\' OR {find}(lower(s.email),:q)>0 OR {find}(lower(m.name),:q)>0 '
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


@router.post('/api/users/{staff_id}/suspend')
def suspend(staff_id: str, body: RoleChange, actor=Depends(current_admin), db: Session=Depends(get_db)):
    if body.confirm != staff_id:
        raise HTTPException(422,'Confirm the account ID')
    try:
        _lock(db)
        authorize(db,actor,privileged=True)
        member=db.scalar(select(Staff).where(Staff.id==staff_id).with_for_update())
        if member is None:
            raise HTTPException(404,'Account not found')
        if not member.active:
            return {'changed':False}
        if member.role=='platform_admin':
            raise HTTPException(409,'Legacy platform admin transition requires review')
        require_admin_retained(_active_admin_ids(db),staff_id)
        if member.role=='owner':
            owners=db.scalars(select(Staff).where(Staff.merchant_id==member.merchant_id,
                        Staff.role=='owner',Staff.active.is_(True)).with_for_update()).all()
            if len(owners)<=1:
                raise HTTPException(409,'Cannot suspend the final active merchant owner')
        # Preserve role and merchant records; invalidate all existing sessions.
        from .security import hasher
        member.active=False
        member.password_hash=hasher.hash(secrets.token_urlsafe(48))
        g=current_grant(db,staff_id)
        if g and not g.revoked:
            db.execute(text('UPDATE platform_admin_grants SET revoked_at=CURRENT_TIMESTAMP,'
                            'auth_version=auth_version+1 WHERE staff_id=:id'),{'id':staff_id})
        _audit(db,actor.staff_id,'account_suspended',staff_id)
        db.commit()
        return {'changed':True}
    except PolicyDenied as exc:
        db.rollback()
        raise HTTPException(403,str(exc)) from None


@router.post('/api/users/{staff_id}/reactivate')
def reactivate(staff_id: str, body: RoleChange, actor=Depends(current_admin), db: Session=Depends(get_db)):
    """Reactivation requires an email-delivered setup link; it never restores an admin grant."""
    if body.confirm != staff_id:
        raise HTTPException(422,'Confirm the account ID')
    try:
        _lock(db)
        authorize(db,actor,privileged=True)
        member=db.scalar(select(Staff).where(Staff.id==staff_id).with_for_update())
        if member is None:
            raise HTTPException(404,'Account not found')
        if member.active:
            return {'changed':False}
        from .models import Merchant
        merchant=db.get(Merchant,member.merchant_id)
        if member.role not in ('owner','manager','staff') or not merchant or merchant.status!='active':
            raise HTTPException(409,'Account requires merchant approval or legacy review')
        # Only accounts suspended via this portal qualify. Do not reactivate
        # rejected applications or never-accepted merchant invitations.
        last=db.execute(text("SELECT action FROM platform_admin_audit WHERE target_id=:id "
                        "AND action IN ('account_suspended','account_reactivation_sent') "
                        "ORDER BY created_at DESC LIMIT 1"),{'id':staff_id}).scalar_one_or_none()
        if last not in ('account_suspended','account_reactivation_sent'):
            raise HTTPException(409,'Use the original merchant enrollment or team invitation flow')
        from .password_recovery import _enabled, _send_reset
        from .merchant_enrollment import enforce_limit
        _enabled(db)
        enforce_limit(db,'admin-reactivate:'+staff_id,max_attempts=3)
        _send_reset(member,invite=True)
        _audit(db,actor.staff_id,'account_reactivation_sent',staff_id)
        db.commit()
        return {'changed':True,'email_sent':True,'active':False}
    except PolicyDenied as exc:
        db.rollback()
        raise HTTPException(403,str(exc)) from None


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
            'production_read_only':True,'test_edit_feature':os.getenv('PRUVS_ADMIN_V2_TEST_BILLING_WRITES','')=='true' and os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower()=='true' and not live_mode()}


class CatalogAction(BaseModel):
    confirmation: str
    config: dict = Field(default_factory=dict)


@router.post('/api/billing/{application}/plans/{plan}/{action}')
def edit_catalog(application: str, plan: str, action: str, body: CatalogAction,
                 actor=Depends(current_admin), db: Session=Depends(get_db)):
    """Sandbox only; use existing catalog services, not duplicate Stripe logic.

    Existing fixed plan keys are supported. New plan creation/archive and
    subscriber migration are deliberately not implemented by this endpoint.
    """
    from app.db.database import SessionLocal
    from app.react_app import billing as core_billing
    from app.models.pruvs_billing import PruvsStripeAccount
    from . import billing as business_billing
    from .billing_models import BusinessBillingAccount
    from .platform_admin_billing_gate import require_test_write, require_no_linked_subscribers
    from sqlalchemy import func
    if application not in ('core','business') or action not in ('save','publish','attach'):
        raise HTTPException(404,'Unknown catalog action')
    core_keys=('free','plus','business')
    business_keys=('starter','growth','enterprise')
    if plan not in (core_keys if application=='core' else business_keys):
        raise HTTPException(404,'Unknown plan')
    if plan=='free' and action!='save':
        raise HTTPException(422,'Free plans cannot have Stripe prices')
    try:
        # Keep platform role lock through the write. Existing service functions
        # commit their own transaction; use separate business work session.
        _lock(db)
        authorize(db,actor,privileged=True)
        with SessionLocal() as core:
            if core.get_bind().dialect.name!='postgresql' or db.get_bind().dialect.name!='postgresql':
                raise PolicyDenied('PostgreSQL staging databases required')
            require_test_write(
                enabled=os.getenv('PRUVS_ADMIN_V2_TEST_BILLING_WRITES','')=='true',
                stage=os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower()=='true',
                production=os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','').lower()=='true',
                mode=os.getenv('PRUVS_STRIPE_MODE','test').lower(),
                key_is_test=os.getenv('STRIPE_SECRET_KEY','').startswith(('sk_test_','rk_test_')),
                core_database=core.execute(text('SELECT current_database()')).scalar_one(),
                business_database=db.execute(text('SELECT current_database()')).scalar_one(),
                confirmation=body.confirmation,action=action)
            if application=='core':
                linked=core.query(PruvsStripeAccount).filter(PruvsStripeAccount.plan==plan,
                    PruvsStripeAccount.subscription_id.is_not(None)).count()
            else:
                if not business_billing.billing_schema_ready(db):
                    raise HTTPException(503,'Business billing schema not ready')
                linked=db.scalar(select(func.count()).select_from(BusinessBillingAccount).where(
                    BusinessBillingAccount.plan==plan,BusinessBillingAccount.subscription_id.is_not(None)))
            require_no_linked_subscribers(linked)
            config=dict(body.config)
            if config.get('currency','ron')!='ron':
                raise HTTPException(422,'RON pricing required')
            if 'version' not in config:
                raise HTTPException(422,'Current plan version required')
            # Keep the guard transaction open while the existing catalog
            # service commits in its own session. Record intent and outcome in
            # separate audit transactions; cross-database writes are not atomic.
            from .db import SessionLocal as BusinessSession
            def record(action_name):
                with BusinessSession()() as log_db:
                    _audit(log_db,actor.staff_id,action_name,application+':'+plan+':'+action)
                    log_db.commit()
            record('test_billing_requested')
            try:
                if application=='core':
                    config['currency']='ron'
                    if action=='save':
                        # Core admin IDs are integers; don't fabricate an ID
                        # for this Business UUID. Audit the actual actor here.
                        result=core_billing.update_plan(core,plan,config,None)
                    elif action=='publish':
                        result=core_billing.publish_plan(plan,config,identity=None,db=core)
                    else:
                        result=core_billing.attach_price(plan,config,identity=None,db=core)
                else:
                    with BusinessSession()() as work:
                        if action=='save':
                            result=business_billing.save_plan(plan,config,staff=None,db=work)
                        elif action=='publish':
                            result=business_billing.publish_plan(plan,config,staff=None,db=work)
                        else:
                            result=business_billing.attach_price(plan,config,staff=None,db=work)
            except Exception:
                record('test_billing_failed')
                raise
            record('test_billing_completed')
            db.commit()
            return result
    except PolicyDenied as exc:
        db.rollback()
        raise HTTPException(403,str(exc)) from None


@router.get('/api/billing/subscribers')
def subscribers(actor=Depends(current_admin), db: Session=Depends(get_db)):
    from app.db.database import SessionLocal
    from app.models.pruvs_billing import PruvsStripeAccount
    from .billing_models import BusinessBillingAccount
    from .billing import billing_schema_ready
    with SessionLocal() as core:
        rows=core.query(PruvsStripeAccount).filter(PruvsStripeAccount.subscription_id.is_not(None)).order_by(
            PruvsStripeAccount.updated_at.desc()).limit(100).all()
        core_rows=[{'user_id':x.user_id,'plan':x.plan,'status':x.status,
                    'period_end':x.current_period_end,'cancel_at_period_end':x.cancel_at_period_end} for x in rows]
    business_rows=[]
    ready=billing_schema_ready(db)
    if ready:
        rows=db.scalars(select(BusinessBillingAccount).where(BusinessBillingAccount.subscription_id.is_not(None)).
              order_by(BusinessBillingAccount.updated_at.desc()).limit(100)).all()
        business_rows=[{'merchant_id':x.merchant_id,'plan':x.plan,'status':x.status,
                         'period_end':x.paid_through,'cancel_at_period_end':x.cancel_at_period_end} for x in rows]
    return {'core':core_rows,'business':business_rows,'business_schema_ready':ready,'limit_per_app':100}


@router.get('/api/billing/events')
def billing_events(actor=Depends(current_admin), db: Session=Depends(get_db)):
    from app.db.database import SessionLocal
    from app.models.pruvs_billing import PruvsStripeEvent
    from .billing_models import BusinessBillingEvent
    from .billing import billing_schema_ready
    with SessionLocal() as core:
        rows=core.query(PruvsStripeEvent).order_by(PruvsStripeEvent.processed_at.desc()).limit(100).all()
        core_rows=[{'event_id':x.event_id,'type':x.event_type,'processed_at':x.processed_at} for x in rows]
    business_rows=[]
    if billing_schema_ready(db):
        rows=db.scalars(select(BusinessBillingEvent).order_by(BusinessBillingEvent.processed_at.desc()).limit(100)).all()
        business_rows=[{'event_id':x.event_id,'type':x.event_type,'processed_at':x.processed_at} for x in rows]
    return {'core':core_rows,'business':business_rows,'limit_per_app':100}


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
