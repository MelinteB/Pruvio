"""Customer acquisition validity, separate from earned rewards and merchant editing."""
from datetime import timezone
from sqlalchemy import select
from .models import Promotion, utcnow

def aware(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value

def campaign_availability(db, program, *, now=None):
    """Standalone published programs need no creative; campaign-linked programs
    need at least one currently published, unexpired creative. No mutations to
    membership, earned rewards, or pending claims.
    """
    now=aware(now or utcnow())
    rows=db.scalars(select(Promotion).where(
        Promotion.program_id==program.id,
        Promotion.merchant_id==program.merchant_id)).all()
    if not rows:
        return {'available':True,'campaign_expires_at':None}
    expirations=[aware(row.expires_at) for row in rows
        if row.status=='published' and row.expires_at is not None
        and aware(row.expires_at)>now
        and (row.published_at is None or aware(row.published_at)<=now)]
    return {'available':bool(expirations),
            'campaign_expires_at':max(expirations).isoformat() if expirations else None}

def campaign_accepts_new_activity(db, program):
    return bool(program and campaign_availability(db,program)['available'])
