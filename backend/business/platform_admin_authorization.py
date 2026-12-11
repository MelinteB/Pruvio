"""Shared platform API boundary during the opt-in v2 transition."""
import hashlib
import hmac
import os
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .config import get_settings
from .db import get_db
from .models import Staff
from .security import merchant_actor, optional_bearer, require_token
from .platform_admin_policy import PolicyDenied
from .platform_admin_sessions import read_session
from .platform_admin_store import authorize, _lock


def enabled():
    return os.getenv('PRUVS_BUSINESS_ADMIN_V2_ENABLED','').lower()=='true'


def key():
    return hmac.new(get_settings().business_jwt_secret.encode(),
                    b'pruvs-business-admin-v2',hashlib.sha256).hexdigest()


def platform_staff(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(optional_bearer),
                   db: Session = Depends(get_db)):
    if not enabled():
        staff=merchant_actor(credentials,db)
        if staff.role!='platform_admin' or not staff.active:
            raise HTTPException(403,'Platform administrator permission required')
        return staff
    try:
        # Legacy merchant tokens fail the admin audience check. Lock all
        # privileged requests so grant revocation and writes serialize.
        privileged=request.method not in ('GET','HEAD','OPTIONS')
        if privileged:
            _lock(db)
        session=read_session(db,require_token(credentials),key())
        authorize(db,session,privileged=privileged)
    except PolicyDenied as exc:
        raise HTTPException(403,str(exc)) from None
    staff=db.get(Staff,session.staff_id)
    if not staff:
        raise HTTPException(403,'Platform administrator permission required')
    # Request-local marker for existing functions that repeat the role check.
    # This never changes the ORM role column or appears in API payloads.
    staff._verified_platform_admin_session=True
    return staff


def require_verified_staff(staff):
    if not staff.active or (not getattr(staff,'_verified_platform_admin_session',False)
                             if enabled() else staff.role!='platform_admin'):
        raise HTTPException(403,'Platform administrator permission required')
    return staff
