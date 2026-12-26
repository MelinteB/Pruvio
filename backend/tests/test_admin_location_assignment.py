from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


def test_admin_only_location_corrections(monkeypatch):
    monkeypatch.setenv('PRUVS_ADMIN_LOCATION_CORRECTIONS','true')
    from app.db.database import get_db
    from app.models.admin_audit import AdminAudit
    from app.react_app.auth import current
    from app.react_app.admin_api import router
    from app.react_app.receipt_location import locations, attach_locations
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE cases (id INTEGER PRIMARY KEY, user_id INTEGER, module TEXT, status TEXT, created_at DATETIME)'))
        conn.execute(text("INSERT INTO cases (id,module) VALUES (7,'split_bill'),(8,'split_bill'),(9,'other')"))
        from pathlib import Path
        migration=Path(__file__).resolve().parents[1]/'migrations'/'c1_location_history.sql'
        conn.execute(text(migration.read_text().split(';')[0].replace('public.','')))
        locations.create(conn)
        AdminAudit.__table__.create(conn)
        conn.execute(locations.insert().values(case_id=8,latitude=0,longitude=11,source='device'))
    app=FastAPI()
    app.include_router(router)
    actor=SimpleNamespace(id=12,is_admin=False)
    app.dependency_overrides[current]=lambda:(actor,None)
    def session():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db]=session
    with TestClient(app) as client:
        def save(cid,**extra):
            return client.post(f'/api/v1/admin/receipts/{cid}/location',json={'latitude':0,'longitude':-21.5,**extra})
        original=dict(latitude=0,longitude=11,source='device')
        assert save(8,previous=original).status_code==403
        assert save(7).status_code==403
        actor.is_admin=True
        assert save(9).status_code==404
        assert save(7,source='device').status_code==422
        assert save(7,longitude=181).status_code==422
        assert save(7).json()=={'latitude':0,'longitude':-21.5,'location_source':'admin'}
        assert save(7,latitude=40).status_code==409
        assert save(8).status_code==409
        monkeypatch.setenv('PRUVS_ADMIN_LOCATION_CORRECTIONS','false')
        assert save(8,previous=original).status_code==403
        monkeypatch.setenv('PRUVS_ADMIN_LOCATION_CORRECTIONS','true')
        assert save(8,previous=original,latitude=95).status_code==422
        assert save(8,previous=original,longitude=11).status_code==422
        assert save(8,previous=original).status_code==200
        assert save(8,previous=original,longitude=12).status_code==409
        assert save(8,previous=dict(latitude=0,longitude=-21.5,source='admin'),longitude=12).status_code==200
    with Session(engine) as db:
        rows=attach_locations(db,[{'id':7},{'id':8}])
        assert rows[0]['latitude']==0 and rows[0]['location_source']=='admin'
        assert rows[1]['longitude']==12 and rows[1]['location_source']=='admin'
        history=db.execute(text('SELECT actor_id, old_source, old_longitude,new_longitude FROM pruvs_location_history ORDER BY old_longitude DESC')).all()
        assert history==[(12,'device',11,-21.5),(12,'admin',-21.5,12)]
        entry,*edits=db.execute(select(AdminAudit).order_by(AdminAudit.id)).scalars()
        assert [e.action for e in edits]==['correct_location','correct_location']
        assert (entry.actor_user_id,entry.record_id,entry.action)==(12,7,'set_location')
