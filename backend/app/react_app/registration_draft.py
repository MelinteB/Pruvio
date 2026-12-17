"""Cancel only a newly created, unverified registration owned by this browser.

Existing/legacy accounts, verified identities, and drafts with dependent records
are never deleted or detached. A cancelled isolated draft releases reservations.
"""
import json,secrets
from datetime import datetime,timedelta
from sqlalchemy import inspect,select,or_
from app.db.database import Base
from app.models.user import User
from app.models.react_session import ReactChallenge
from app.models.verification_code import VerificationCode
from app.react_app.auth import digest,secure

COOKIE='pruvs_registration_draft'
PURPOSE='registration-draft'
PATH='/api/v1/auth'
def snapshot(u):
    return digest(json.dumps([u.id,u.email,u.phone_number,u.username,u.password_hash],separators=(',',':')))

def bind(db,user,response):
    token=secrets.token_urlsafe(32)
    key=digest(token)
    db.add(ReactChallenge(id=key,purpose=PURPOSE,user_id=user.id,challenge=snapshot(user),
                          binding_hash=key,expires_at=datetime.utcnow()+timedelta(days=1)))
    db.commit()
    response.set_cookie(COOKIE,token,max_age=86400,path=PATH,secure=secure(),httponly=True,samesite='strict')

def clear(response):
    response.delete_cookie(COOKIE,path=PATH,secure=secure(),httponly=True,samesite='strict')

def has_other_records(db,uid):
    # Include mapped foreign keys and legacy user-id columns. Do not detach a
    # pending guest who has since been associated with an invitation or data.
    inspector=inspect(db.get_bind())
    existing=set(inspector.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name in ('users','verification_codes','pruvs_react_challenges') or table.name not in existing:
            continue
        columns=[c for c in table.columns if c.name=='user_id' or c.name.endswith('_user_id') or
                 any(f.column.table.name=='users' and f.column.name=='id' for f in c.foreign_keys)]
        if columns and db.execute(select(1).select_from(table).where(or_(*(c==uid for c in columns))).limit(1)).first():
            return True
    return False

def cancel(db,request,response):
    clear(response)
    raw=request.cookies.get(COOKIE,'')
    if not raw:return {'released':False,'reason':'no_owned_draft'}
    row=db.query(ReactChallenge).filter_by(id=digest(raw),purpose=PURPOSE).with_for_update().first()
    if not row or row.expires_at<=datetime.utcnow():
        return {'released':False,'reason':'no_owned_draft'}
    u=db.query(User).filter_by(id=row.user_id).with_for_update().populate_existing().first()
    if (not u or u.status!='pending_join' or u.is_email_verified or u.is_phone_verified or u.is_admin
        or not secrets.compare_digest(row.challenge,snapshot(u))):
        return {'released':False,'reason':'draft_changed'}
    verified=db.query(VerificationCode.id).filter(VerificationCode.user_id==u.id,
                    VerificationCode.status.in_(['verified','consumed'])).first()
    if verified or has_other_records(db,u.id):
        return {'released':False,'reason':'verification_or_activity_exists'}
    # Preserve the row, release only the unverified draft's contact reservations.
    marker='cancelled-'+secrets.token_hex(16)
    db.query(VerificationCode).filter_by(user_id=u.id,status='pending').update(
        {'status':'expired','code_ciphertext':None},synchronize_session=False)
    db.query(ReactChallenge).filter_by(user_id=u.id).delete(synchronize_session=False)
    u.status='cancelled_registration'
    u.email=None;u.phone_number=marker;u.username=marker;u.username_key=marker
    u.name=None;u.password_hash=None;u.accepted_terms=False;u.accepted_privacy=False
    u.notifications_opt_in=False;u.marketing_opt_in=False;u.updated_at=datetime.utcnow()
    db.commit()
    return {'released':True}
