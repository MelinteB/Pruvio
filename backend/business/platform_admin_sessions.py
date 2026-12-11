"""One-use email step-up challenges and password-bound platform JWTs."""
import hashlib
import hmac
import secrets
from datetime import datetime, timezone

import jwt
from sqlalchemy import text
from .platform_admin_policy import PlatformSession, PolicyDenied
from .platform_admin_store import authorize, current_grant, _lock, _audit

AUDIENCE = 'pruvs-business-admin'
ISSUER = 'pruvs-business'


def digest(key, challenge, code):
    return hmac.new(key.encode(), f'admin-otp:{challenge}:{code}'.encode(), hashlib.sha256).hexdigest()


def password_version(value):
    return hashlib.sha256(value.encode()).hexdigest()


def timestamp():
    return int(datetime.now(timezone.utc).timestamp())


def bootstrap_allowed(db, staff, configured_email, enabled):
    if not enabled or not staff.active or staff.email.strip().lower() != configured_email.strip().lower():
        return False
    if db.execute(text('SELECT count(*) FROM platform_admin_grants')).scalar_one():
        return False
    # An existing different legacy administrator must be transitioned explicitly.
    return not db.execute(text("SELECT count(*) FROM merchant_staff WHERE role='platform_admin' AND id<>:id"),
                          {'id': staff.id}).scalar_one()


def start_challenge(db, staff, key, *, bootstrap_email='', bootstrap_enabled=False, now=None):
    now = timestamp() if now is None else now
    _lock(db)
    grant = current_grant(db, staff.id)
    bootstrap = grant is None and bootstrap_allowed(db, staff, bootstrap_email, bootstrap_enabled)
    if not bootstrap and (not grant or grant.revoked or not grant.staff_active or not grant.email_verified):
        raise PolicyDenied('Invalid administrator credentials')
    db.execute(text('DELETE FROM platform_admin_challenges WHERE expires_at<=:now OR staff_id=:id'),
               {'now': now, 'id': staff.id})
    challenge = secrets.token_urlsafe(32)
    code = f'{secrets.randbelow(100000000):08d}'
    db.execute(text('INSERT INTO platform_admin_challenges '
                    '(id, staff_id, email, password_version, grant_version, code_digest, expires_at, attempts) '
                    'VALUES (:challenge,:staff,:email,:pv,:version,:digest,:expires,0)'),
               dict(challenge=challenge, staff=staff.id, email=staff.email.strip().lower(),
                    pv=password_version(staff.password_hash), version=0 if bootstrap else grant.version,
                    digest=digest(key, challenge, code), expires=now+300))
    return challenge, code


def finish_challenge(db, challenge, code, key, *, bootstrap_email='', bootstrap_enabled=False, now=None):
    """Return token or None. Caller MUST commit even when code is invalid."""
    now = timestamp() if now is None else now
    _lock(db)
    row = db.execute(text('SELECT c.*, s.password_hash AS current_hash, s.email AS current_email, '
                          's.active AS active, s.id AS staff_pk FROM platform_admin_challenges c '
                          'JOIN merchant_staff s ON s.id=c.staff_id WHERE c.id=:id'),
                     {'id': challenge}).mappings().one_or_none()
    if row is None:
        return None
    if row['expires_at'] <= now or row['attempts'] >= 5 or not row['active']:
        db.execute(text('DELETE FROM platform_admin_challenges WHERE id=:id'), {'id': challenge})
        return None
    if not hmac.compare_digest(row['code_digest'], digest(key, challenge, code)):
        db.execute(text('UPDATE platform_admin_challenges SET attempts=attempts+1 WHERE id=:id'), {'id': challenge})
        return None
    db.execute(text('DELETE FROM platform_admin_challenges WHERE id=:id'), {'id': challenge})
    if (row['current_email'].strip().lower() != row['email'] or
            not hmac.compare_digest(row['password_version'], password_version(row['current_hash']))):
        return None
    version = row['grant_version']
    if version == 0:
        from types import SimpleNamespace
        staff = SimpleNamespace(id=row['staff_id'], email=row['current_email'], active=row['active'])
        if not bootstrap_allowed(db, staff, bootstrap_email, bootstrap_enabled):
            return None
        db.execute(text('INSERT INTO platform_admin_grants (staff_id,verified_email,email_verified_at) '
                        'VALUES (:id,:email,:verified)'), dict(id=staff.id, email=row['email'],
                         verified=datetime.fromtimestamp(now, timezone.utc)))
        _audit(db, staff.id, 'verified_first_admin', staff.id)
        version = 1
    session = PlatformSession(row['staff_id'], AUDIENCE, version, datetime.fromtimestamp(now, timezone.utc))
    try:
        authorize(db, session)
    except PolicyDenied:
        return None
    _audit(db, session.staff_id, 'admin_login', session.staff_id)
    return jwt.encode({'sub': session.staff_id, 'iss': ISSUER, 'aud': AUDIENCE,
                       'iat': now, 'exp': now+900, 'jti': secrets.token_hex(16),
                       'gv': version, 'pv': row['password_version'], 'mfa': now}, key, algorithm='HS256')


def read_session(db, token, key):
    try:
        data = jwt.decode(token, key, algorithms=['HS256'], issuer=ISSUER, audience=AUDIENCE,
                          options={'require': ['sub','iss','aud','iat','exp','jti','gv','pv','mfa']})
        if type(data['gv']) is not int or type(data['mfa']) is not int or data['mfa'] != data['iat']:
            raise ValueError('invalid session')
        row = db.execute(text('SELECT password_hash FROM merchant_staff WHERE id=:id'),
                         {'id': data['sub']}).scalar_one_or_none()
        if row is None or not hmac.compare_digest(data['pv'], password_version(row)):
            raise ValueError('invalid session')
        session = PlatformSession(data['sub'], AUDIENCE, data['gv'], datetime.fromtimestamp(data['mfa'], timezone.utc))
        authorize(db, session)
        return session
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError) as exc:
        raise PolicyDenied('Invalid or expired administrator session') from exc
