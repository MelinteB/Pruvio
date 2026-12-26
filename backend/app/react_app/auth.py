import hashlib
import os
import secrets
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, Request, Response
from app.react_app.session_scope import verify_read_account
from app.db.database import get_db
from app.models.user import User
from app.models.react_session import ReactSession, ReactRateLimit
from app.models.push_notification import PushGrant, PushDevice

COOKIE='pruvs_session'
CSRF_COOKIE='pruvs_csrf'

def digest(value): return hashlib.sha256(value.encode()).hexdigest()

def secure(): return os.getenv('PUBLIC_BASE_URL','https://pruvs.io').startswith('https://')

def origin_allowed(origin):
    return origin == os.getenv('PUBLIC_BASE_URL','https://pruvs.io').rstrip('/')

def current(request:Request,db=Depends(get_db)):
    token=request.cookies.get(COOKIE,'')
    session=db.get(ReactSession,digest(token)) if token else None
    user=db.get(User,session.user_id,populate_existing=True) if session and session.expires_at>datetime.utcnow() else None
    if not user or user.status!='active':raise HTTPException(401,'Sign in to continue.')
    if request.method in ('GET','HEAD'):
        verify_read_account(request, user.id)
    elif request.method != 'OPTIONS':
        csrf=request.headers.get('X-CSRF-Token','')
        if not csrf or not secrets.compare_digest(digest(csrf),session.csrf_hash):raise HTTPException(403,'Session changed. Reload this page.')
        if request.headers.get('X-Pruvs-User') != str(user.id):raise HTTPException(409,'Account changed in another tab. Reload this page.')
    return user,session

def admin(identity=Depends(current)):
    if not identity[0].is_admin:raise HTTPException(403,'Administrator access is required.')
    return identity

def revoke(db,key):
    db.query(PushDevice).filter_by(grant_hash=key).update({'active':False,'test_hash':None})
    db.query(PushGrant).filter_by(token_hash=key).update({'active':False})
    db.query(ReactSession).filter_by(token_hash=key).delete()

def revoke_user(db,uid):
    from app.models.react_session import ReactChallenge
    db.query(ReactChallenge).filter(ReactChallenge.user_id==uid,ReactChallenge.purpose.in_(["android-device-key","android-device-login","android-device-enroll",
        "register","passkey-signup","receipt_review"])).delete(synchronize_session=False)
    db.query(PushDevice).filter_by(user_id=uid).update({'active':False,'test_hash':None})
    db.query(PushGrant).filter_by(user_id=uid).update({'active':False})
    db.query(ReactSession).filter_by(user_id=uid).delete()

def issue(db,user,request,response):
    if user.status!='active':raise HTTPException(401,'Account unavailable.')
    old=request.cookies.get(COOKIE)
    if old:revoke(db,digest(old))
    token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32);expiry=datetime.utcnow()+timedelta(days=30)
    key=digest(token)
    db.add(ReactSession(token_hash=key,user_id=user.id,csrf_hash=digest(csrf),expires_at=expiry))
    db.add(PushGrant(token_hash=key,user_id=user.id,expires_at=expiry,active=True))
    db.commit()
    response.set_cookie(COOKIE,token,httponly=True,secure=secure(),samesite='lax',max_age=2592000,path='/')
    response.set_cookie(CSRF_COOKIE,csrf,httponly=False,secure=secure(),samesite='lax',max_age=2592000,path='/')
    return {'user':profile(user),'csrf':csrf}

def profile(u):
    fields=['id','name','username','email','phone_number','is_admin','status','is_email_verified',
            'preferred_language','notifications_opt_in','marketing_opt_in','payment_recipient_name',
            'payment_iban','payment_bank_name','payment_bic','revolut_payment_link','payment_note']
    return {k:getattr(u,k,None) for k in fields}

def limit(db,request,bucket,maximum=15):
    # The client connection address is used, not a caller-controlled forwarded header.
    key=digest(bucket+':'+(request.client.host if request.client else 'unknown'))
    now=datetime.utcnow()
    # Atomic UPSERT handles concurrent first requests as well as existing buckets.
    from sqlalchemy import case, or_
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    dialect=db.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise HTTPException(503,'Authentication temporarily unavailable.')
    table=ReactRateLimit.__table__
    expired=table.c.reset_at<=now
    reset=now+timedelta(minutes=10)
    insert=pg_insert if dialect=='postgresql' else sqlite_insert
    stmt=insert(table).values(id=key,count=1,reset_at=reset).on_conflict_do_update(
        index_elements=[table.c.id],
        set_={'count':case((expired,1),else_=table.c.count+1),
              'reset_at':case((expired,reset),else_=table.c.reset_at)},
        where=or_(expired,table.c.count<maximum)).returning(table.c.count)
    count=db.execute(stmt).scalar_one_or_none()
    db.commit()
    if count is None:raise HTTPException(429,'Too many attempts. Try again in 10 minutes.',headers={'Retry-After':'600'})

def push_identity(identity=Depends(current),db=Depends(get_db)):
    user,session=identity
    grant=db.get(PushGrant,session.token_hash)
    if not grant or not grant.active:raise HTTPException(401,'Sign in again to set up notifications.')
    return grant
