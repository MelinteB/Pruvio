"""Campaign location policy for receipts already authorized by the caller."""
from math import asin, cos, radians, sin, sqrt
from fastapi import HTTPException
from sqlalchemy import select
from .receipt_location import locations


def stored_point(db, case_id):
    row = db.execute(select(locations).where(
        locations.c.case_id == case_id,
        locations.c.source.in_(('device', 'admin')),
    )).first()
    if row is None:
        return None
    point = dict(latitude=row.latitude, longitude=row.longitude)
    if row.source == 'admin':
        return {**point, 'source': 'admin'}
    return {**point, 'source': 'scan', 'gps': point}


def in_range(point, policy):
    store = policy.get('store') or {}
    radius = policy.get('radius_m')
    def valid(p):
        return all(type(p.get(k)) in (int, float) and -limit <= p[k] <= limit
                   for k, limit in [('latitude', 90), ('longitude', 180)])
    if not valid(store) or type(radius) not in (int, float) or not 0 < radius <= 5000:
        raise HTTPException(502, 'Campaign location unavailable')
    if not valid(point):
        return False
    a, b = radians(point['latitude']), radians(store['latitude'])
    h = sin((b-a)/2)**2 + cos(a)*cos(b)*sin(radians(store['longitude']-point['longitude'])/2)**2
    return 12742017.6 * asin(min(1, sqrt(h))) <= radius


def campaign_position(db, case_id, policy, payload, fallback):
    if not policy.get('required'):
        return fallback(payload)
    # Re-read after eligibility. Neither coordinates nor provenance come from
    # the customer when the server holds a device or admin location.
    stored = stored_point(db, case_id)
    if stored:
        if not in_range(stored, policy):
            raise HTTPException(422, 'Saved receipt location is outside the campaign radius.')
        return stored
    return fallback(payload)
