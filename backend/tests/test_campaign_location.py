from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.react_app.campaign_location import campaign_position, stored_point, in_range
from app.react_app.receipt_location import locations, parse_location

STORE = dict(latitude=44.42, longitude=26.10)
POLICY = dict(store=STORE, radius_m=500, required=True)


@pytest.fixture
def db():
    engine = create_engine('sqlite://')
    with Session(engine) as session:
        session.connection().exec_driver_sql(
            'CREATE TABLE pruvs_receipt_location(case_id INTEGER PRIMARY KEY, latitude FLOAT, longitude FLOAT, source TEXT)')
        yield session
    engine.dispose()


@pytest.mark.parametrize('source', ['device','admin'])
def test_saved_point_wins_and_cannot_be_substituted(db, source):
    db.execute(locations.insert().values(case_id=8, source=source, **STORE))
    def unexpected(_):
        pytest.fail('must ignore customer location')
    point = campaign_position(db, 8, POLICY, {}, unexpected)
    assert point['latitude'] == STORE['latitude']
    assert point['source'] == ('admin' if source == 'admin' else 'scan')
    assert ('gps' in point) == (source == 'device')
    assert stored_point(db, 9) is None
    far = dict(POLICY, store=dict(STORE, longitude=27))
    assert not in_range(point, far)
    with pytest.raises(HTTPException) as ex:
        campaign_position(db, 8, far, far['store'], unexpected)
    assert ex.value.status_code == 422


def test_manual_entry_is_never_admin_evidence(db):
    db.execute(locations.insert().values(case_id=4,source='manual',**STORE))
    assert campaign_position(db,4,POLICY,None,lambda _: 'fallback') == 'fallback'
    with pytest.raises(ValueError):
        parse_location('{"latitude":44,"longitude":26,"source":"admin"}')


def test_business_checks_admin_distance_even_in_strict_mode(monkeypatch):
    from business.pilot_v06 import require_receipt_location
    monkeypatch.setenv('PRUVS_RECEIPT_LOCATION_CHECK_ENABLED','true')
    monkeypatch.setenv('PRUVS_RECEIPT_LOCATION_RADIUS_METERS','500')
    monkeypatch.setenv('PRUVS_LOCATION_TEST_MODE','false')
    store=SimpleNamespace(**STORE)
    proof={'location':dict(STORE,source='admin')}
    require_receipt_location(proof,store)
    with pytest.raises(HTTPException):
        require_receipt_location({'location':dict(STORE,source='manual')},store)
    proof['location']['longitude']=26.11
    with pytest.raises(HTTPException):
        require_receipt_location(proof,store)
