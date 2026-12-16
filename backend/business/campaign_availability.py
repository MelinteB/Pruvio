"""Customer acquisition validity, separate from earned rewards and merchant editing."""
from datetime import timezone
from sqlalchemy import select, or_
from .models import Promotion, utcnow

def aware(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value

def promotion_time_filters(now):
    return (Promotion.status=='published',Promotion.expires_at.is_not(None),
            Promotion.expires_at>now,
            or_(Promotion.published_at.is_(None),Promotion.published_at<=now))

def promotion_is_current(promotion, now):
    expires=aware(promotion.expires_at)
    published=aware(promotion.published_at)
    now=aware(now)
    return bool(promotion.status=='published' and expires and expires>now
                and (published is None or published<=now))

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
        if promotion_is_current(row,now)]
    return {'available':bool(expirations),
            'campaign_expires_at':max(expirations).isoformat() if expirations else None}

def campaign_accepts_new_activity(db, program):
    return bool(program and campaign_availability(db,program)['available'])
