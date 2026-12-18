"""Android device credentials. A session is always revoked on logout."""
import base64
import secrets
from datetime import datetime, timedelta

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete

from app.db.database import get_db
from app.models.react_session import ReactChallenge as Row, ReactSession
from app.models.user import User
from app.react_app.auth import COOKIE, current, digest, issue, limit, secure

router = APIRouter(prefix='/biometric')
KEY = 'android-device-key'
LOGIN = 'android-device-login'
ENROLL = 'android-device-enroll'
BIND = 'pruvs_device_attempt'
PATH = '/api/v1/mobile/biometric'
INVALID = 'Sign in again to set up fingerprint access.'


class Device(BaseModel):
    device: str = Field(pattern=r'^[a-f0-9]{64}$')


class Proof(Device):
    nonce: str = Field(pattern=r'^[a-f0-9]{64}$')
    signature: str = Field(min_length=8, max_length=128)


class Enrollment(Proof):
    public_key: str = Field(min_length=64, max_length=180)


def device_id(device):
    return digest('android-key:' + device)


def verify(public, proof, action):
    try:
        key = serialization.load_der_public_key(base64.b64decode(public, validate=True))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError()
        message = f'pruvs-android-v1:{action}:{proof.device}:{proof.nonce}'.encode()
        key.verify(base64.b64decode(proof.signature, validate=True), message, ec.ECDSA(hashes.SHA256()))
    except (ValueError, TypeError, InvalidSignature, UnsupportedAlgorithm):
        raise HTTPException(401, INVALID)


def challenge(db, purpose, binding, device, uid):
    now = datetime.utcnow()
    db.execute(delete(Row).where(Row.purpose.in_([KEY, LOGIN, ENROLL]), Row.expires_at <= now))
    nonce = secrets.token_hex(32)
    db.add(Row(id=digest(purpose + nonce), purpose=purpose, binding_hash=binding,
               challenge=device, user_id=uid, expires_at=now + timedelta(seconds=120)))
    db.commit()
    return {'nonce': nonce}


def consume(db, purpose, proof, binding, uid):
    claimed = db.execute(delete(Row).where(
        Row.id == digest(purpose + proof.nonce), Row.purpose == purpose,
        Row.binding_hash == binding, Row.user_id == uid, Row.challenge == proof.device,
        Row.expires_at > datetime.utcnow()).returning(Row.id)).first()
    if not claimed:
        raise HTTPException(401, INVALID)


@router.post('/setup')
def setup(body: Device, request: Request, identity=Depends(current), db=Depends(get_db)):
    user, session = identity
    limit(db, request, 'device-setup', 15)
    if session.created_at < datetime.utcnow() - timedelta(minutes=10):
        raise HTTPException(403, 'Sign in again before enabling fingerprint access.')
    return challenge(db, ENROLL, session.token_hash, body.device, user.id)


@router.post('/enroll')
def enroll(body: Enrollment, identity=Depends(current), db=Depends(get_db)):
    user, session = identity
    verify(body.public_key, body, 'enroll')
    consume(db, ENROLL, body, session.token_hash, user.id)
    if db.get(Row, device_id(body.device)):
        raise HTTPException(409, INVALID)
    db.add(Row(id=device_id(body.device), purpose=KEY, challenge=body.public_key,
               user_id=user.id, binding_hash=digest(body.public_key),
               expires_at=datetime.utcnow() + timedelta(days=90)))
    db.commit()
    return {'enabled': True}


@router.post('/disable')
def disable(body: Device, identity=Depends(current), db=Depends(get_db)):
    db.execute(delete(Row).where(Row.id == device_id(body.device),
                                 Row.purpose == KEY, Row.user_id == identity[0].id))
    db.commit()
    return {'enabled': False}


@router.post('/challenge')
def begin(body: Device, request: Request, response: Response, db=Depends(get_db)):
    limit(db, request, 'device-login', 30)
    key = db.get(Row, device_id(body.device))
    if not key or key.purpose != KEY or key.expires_at <= datetime.utcnow():
        raise HTTPException(401, INVALID)
    binding = secrets.token_urlsafe(32)
    response.set_cookie(BIND, binding, max_age=120, path=PATH, httponly=True,
                        secure=secure(), samesite='strict')
    return challenge(db, LOGIN, digest(binding), body.device, key.user_id)


@router.post('/login')
def login(body: Proof, request: Request, response: Response, db=Depends(get_db)):
    limit(db, request, 'device-proof', 30)
    old = request.cookies.get(COOKIE)
    session = db.get(ReactSession, digest(old)) if old else None
    if session and session.expires_at > datetime.utcnow():
        raise HTTPException(409, 'Already signed in.')
    key = db.query(Row).filter_by(id=device_id(body.device), purpose=KEY).with_for_update().first()
    if not key or key.expires_at <= datetime.utcnow():
        raise HTTPException(401, INVALID)
    verify(key.challenge, body, 'login')
    consume(db, LOGIN, body, digest(request.cookies.get(BIND, '')), key.user_id)
    user = db.get(User, key.user_id)
    if not user or user.status != 'active':
        raise HTTPException(401, INVALID)
    response.delete_cookie(BIND, path=PATH, httponly=True, secure=secure(), samesite='strict')
    return issue(db, user, request, response)
