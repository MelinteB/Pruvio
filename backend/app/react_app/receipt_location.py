"""Opt-in receipt coordinates. Deliberately separate from public receipt and split views."""
import json
import math
import os
from sqlalchemy import Column, Float, ForeignKey, Integer, String, Table, select
from app.db.database import Base

locations = Table(
    'pruvs_receipt_location', Base.metadata,
    Column('case_id', Integer, ForeignKey('cases.id', ondelete='CASCADE'), primary_key=True),
    Column('latitude', Float, nullable=False),
    Column('longitude', Float, nullable=False),
    Column('source', String(8), nullable=False),
)


def parse_location(raw):
    if raw is None:
        return None
    if len(raw) > 256:
        raise ValueError('Invalid receipt location')
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {'latitude', 'longitude', 'source'}:
        raise ValueError('Invalid receipt location')
    if data['source'] not in ('device', 'manual'):
        raise ValueError('Invalid location source')
    for key, bound in (('latitude', 90), ('longitude', 180)):
        value = data[key]
        if type(value) not in (int, float) or not -bound <= value <= bound or not math.isfinite(value):
            raise ValueError('Invalid coordinate')
        data[key] = round(float(value), 6)
    return data


def corrections_enabled():
    return os.getenv('PRUVS_ADMIN_LOCATION_CORRECTIONS', 'true').strip().lower() == 'true'


def attach_locations(db, rows, key='id'):
    """Only call after admin authorization and pagination. One lookup per page."""
    if not rows:
        return rows
    keys = [row[key] for row in rows]
    found = {r.case_id: r for r in db.execute(select(locations).where(locations.c.case_id.in_(keys)))}
    for row in rows:
        location = found.get(row[key])
        row.update(can_correct_location=corrections_enabled(), latitude=location.latitude if location else None,
                   longitude=location.longitude if location else None,
                   location_source=location.source if location else None)
    return rows
