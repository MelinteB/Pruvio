"""Transactional storage for the Issue #81 foundation.

The caller owns the transaction (commit/rollback) and must authenticate the
session and any email proof before calling this module. Do not mount directly
as an HTTP API. The guard lock must also cover future account suspension and
bootstrap writers. SQLite is supported only for sequential unit tests.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text

from .platform_admin_policy import (
    PlatformGrant, PlatformSession, PolicyDenied, require_platform,
    require_admin_retained, effective_script,
)


def _now():
    return datetime.now(timezone.utc)


def _audit(db, actor_id, action, target_id):
    db.execute(text('INSERT INTO platform_admin_audit (id, actor_staff_id, action, target_id) '
                    'VALUES (:id, :actor, :action, :target)'),
               dict(id=str(uuid4()), actor=actor_id, action=action, target=target_id))


def _lock(db):
    dialect = db.get_bind().dialect.name
    if dialect not in ('postgresql', 'sqlite'):
        raise PolicyDenied('Unsupported platform database')
    suffix = ' FOR UPDATE' if dialect == 'postgresql' else ''
    if db.execute(text('SELECT id FROM platform_admin_guard WHERE id=1' + suffix)).scalar_one_or_none() != 1:
        raise PolicyDenied('Platform admin schema not ready')


def current_grant(db, staff_id):
    row = db.execute(text('SELECT s.id, s.active, s.email, g.verified_email, '
                          'g.revoked_at, g.auth_version '
                          'FROM merchant_staff s JOIN platform_admin_grants g ON g.staff_id=s.id '
                          'WHERE s.id=:id'), {'id': staff_id}).mappings().one_or_none()
    if row is None:
        return None
    return PlatformGrant(row['id'], bool(row['active']),
                         row['email'].strip().lower() == row['verified_email'],
                         row['revoked_at'] is not None, row['auth_version'])


def authorize(db, session: PlatformSession, *, privileged=False, now=None):
    require_platform(current_grant(db, session.staff_id), session,
                     privileged=privileged, now=now)


def _active_admin_ids(db):
    return set(db.execute(text('SELECT s.id FROM merchant_staff s '
                               'JOIN platform_admin_grants g ON g.staff_id=s.id '
                               'WHERE s.active=TRUE AND g.revoked_at IS NULL '
                               'AND lower(trim(s.email))=g.verified_email')).scalars())


def revoke_platform_role(db, actor: PlatformSession, target_id: str, *, now=None):
    now = now or _now()
    _lock(db)
    authorize(db, actor, privileged=True, now=now)
    target = current_grant(db, target_id)
    if target is None or target.revoked:
        return False
    require_admin_retained(_active_admin_ids(db), target_id)
    db.execute(text('UPDATE platform_admin_grants SET revoked_at=:now, '
                    'auth_version=auth_version+1 WHERE staff_id=:target'),
               {'now': now, 'target': target_id})
    _audit(db, actor.staff_id, 'platform_role_revoked', target_id)
    return True


def grant_platform_role(db, actor: PlatformSession, target_id: str, *,
                        verified_email: str, verified_at: datetime, now=None):
    """Email proof is trusted server-side data, never an HTTP request field."""
    now = now or _now()
    _lock(db)
    authorize(db, actor, privileged=True, now=now)
    row = db.execute(text('SELECT email, active FROM merchant_staff WHERE id=:target'),
                     {'target': target_id}).mappings().one_or_none()
    email = verified_email.strip().lower()
    if (row is None or not row['active'] or row['email'].strip().lower() != email
            or verified_at.tzinfo is None or now.tzinfo is None or verified_at > now):
        raise PolicyDenied('Verified active account required')
    grant = current_grant(db, target_id)
    if grant and not grant.revoked and grant.email_verified:
        return False
    db.execute(text('INSERT INTO platform_admin_grants '
                    '(staff_id, verified_email, email_verified_at, granted_at, granted_by_staff_id) '
                    'VALUES (:target, :email, :verified_at, :now, :actor) '
                    'ON CONFLICT(staff_id) DO UPDATE SET verified_email=excluded.verified_email, '
                    'email_verified_at=excluded.email_verified_at, granted_at=excluded.granted_at, '
                    'granted_by_staff_id=excluded.granted_by_staff_id, revoked_at=NULL, '
                    'auth_version=platform_admin_grants.auth_version+1'),
               dict(target=target_id, email=email, verified_at=verified_at, now=now,
                    actor=actor.staff_id))
    _audit(db, actor.staff_id, 'platform_role_granted', target_id)
    return True


def create_script_revision(db, actor: PlatformSession, language: str, script: str, *, now=None):
    _lock(db)
    authorize(db, actor, privileged=True, now=now)
    script = script.strip()
    if language not in ('en', 'ro') or not 1 <= len(script) <= 4000:
        raise PolicyDenied('Invalid campaign script revision')
    version = str(uuid4())
    db.execute(text('INSERT INTO platform_ai_script_versions '
                    '(id, language, script, created_by_staff_id) VALUES (:id,:lang,:script,:actor)'),
               dict(id=version, lang=language, script=script, actor=actor.staff_id))
    _audit(db, actor.staff_id, 'ai_script_drafted', version)
    return version


def publish_script_revision(db, actor: PlatformSession, language: str, version: str, *, now=None):
    """Publishing an old immutable revision restores its content without rewriting history."""
    _lock(db)
    authorize(db, actor, privileged=True, now=now)
    if language not in ('en', 'ro') or not db.execute(text(
        'SELECT id FROM platform_ai_script_versions WHERE language=:lang AND id=:id'),
        dict(lang=language, id=version)).scalar_one_or_none():
        raise PolicyDenied('Unknown campaign script revision')
    db.execute(text('INSERT INTO platform_ai_script_publications '
                    '(language, version_id, published_by_staff_id) VALUES (:lang,:id,:actor) '
                    'ON CONFLICT(language) DO UPDATE SET version_id=excluded.version_id, '
                    'published_by_staff_id=excluded.published_by_staff_id, published_at=CURRENT_TIMESTAMP'),
               dict(lang=language, id=version, actor=actor.staff_id))
    _audit(db, actor.staff_id, 'ai_script_published', version)


def resolve_script(db, language: str, custom: str | None, fallback: str):
    if language not in ('en', 'ro'):
        raise PolicyDenied('Unsupported campaign language')
    published = db.execute(text('SELECT v.script FROM platform_ai_script_publications p '
                                'JOIN platform_ai_script_versions v ON v.id=p.version_id '
                                'AND v.language=p.language WHERE p.language=:lang'),
                           {'lang': language}).scalar_one_or_none()
    return effective_script(custom, published, fallback)
