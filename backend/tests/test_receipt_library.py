"""Exercise visibility and pagination in the real history query."""
from datetime import datetime
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.react_app import api, receipt_labels
from app.models.history_visibility import HistoryVisibility


def test_library_origin_and_search_before_pagination(monkeypatch):
    engine = create_engine("sqlite://")
    for model in [api.Case, HistoryVisibility, api.ReceiptGroupMembership]:
        model.__table__.create(engine)
    with Session(engine) as db:
        db.add_all(api.Case(id=i,user_id=1 if i<=35 else 2,created_at=datetime(2026,1,1))
                   for i in range(1,39))
        db.add(HistoryVisibility(user_id=1,kind='bill',source_id=37,state='removed'))
        db.commit()
        monkeypatch.setattr(api.bills,'list_split_bill_sessions_for_user',
                            lambda *_:[dict(session_id=i,case_id=i,status='open') for i in (1,36,37)])
        monkeypatch.setattr(api.receipts,'get_receipt_view',lambda db,i,**kw:dict(case_id=i))
        monkeypatch.setattr(receipt_labels,'receipt_labels',
                            lambda db,ids:{i:'Café' if i in (1,36,37,38) else 'Market' for i in ids})

        def library(**kw):
            return api.history(identity=(SimpleNamespace(id=1),),db=db,offset=0,**kw)

        assert library()['group_count']==36
        assert library(origin='mine')['group_count']==35
        assert library(origin='received')['group_order']==[36]
        assert library(merchant='CAFÉ')['group_order']==[36,1]
        assert library(origin='mine',split_status='open')['bills'][0]['source_owned']
        assert library(origin='received',view='removed')['group_order']==[37]
        assert library(merchant='none')['group_count']==0
        with pytest.raises(api.HTTPException):
            library(origin='invalid')


def test_wallet_candidates_batch_only_owned_receipts(monkeypatch):
    from sqlalchemy import event
    from app.react_app import loyalty_api, bill_library
    engine=create_engine('sqlite://')
    item=bill_library.bills.ReceiptItem
    for model in (api.Case,item,bill_library.Document,bill_library.ExternalOCRRequest):
        model.__table__.create(engine)
    with Session(engine) as db:
        for i in range(1,23):
            db.add(api.Case(id=i,user_id=2 if i==22 else 1,created_at=datetime(2026,1,i)))
            db.add(item(case_id=i,document_id=i,name='coffee',total_price=3.45,currency='EUR'))
        db.commit()
        monkeypatch.setattr(loyalty_api,'config',lambda:('test','test-secret'))
        calls=[]
        event.listen(engine,'before_cursor_execute',lambda *args:calls.append(1))
        rows=loyalty_api.receipt_candidates(identity=(SimpleNamespace(id=1),),db=db)['receipts']
        assert len(calls)==4
        assert [row['case_id'] for row in rows]==list(range(21,1,-1))
        assert all(row['receipt_total']==3.45 and row['currency']=='EUR' for row in rows)
        assert all(not row['matched_to_store'] and 'items' not in row for row in rows)


def test_wallet_older_receipts_search_is_owned_and_paginated(monkeypatch):
    from app.react_app import loyalty_api, bill_library
    engine=create_engine('sqlite://')
    item=bill_library.bills.ReceiptItem
    for model in (api.Case,item,bill_library.Document,bill_library.ExternalOCRRequest):
        model.__table__.create(engine)
    with Session(engine) as db:
        db.add_all(api.Case(id=i,user_id=1 if i<=45 else 2,created_at=datetime(2026,1,1))
                   for i in range(1,48))
        db.commit()
        monkeypatch.setattr(loyalty_api,'config',lambda:('test','test-secret'))
        monkeypatch.setattr(receipt_labels,'receipt_labels',lambda db,ids:{i:'Café' if i in (1,46) else 'Market' for i in ids})
        identity=(SimpleNamespace(id=1),)
        second=loyalty_api.search_receipt_candidates(q='',offset=20,identity=identity,db=db)
        assert second['count']==45 and second['next_offset']==40
        assert [x['case_id'] for x in second['receipts']]==list(range(25,5,-1))
        match=loyalty_api.search_receipt_candidates(q='CAFÉ',offset=0,identity=identity,db=db)
        assert match['count']==1 and match['receipts'][0]['case_id']==1
        assert loyalty_api.search_receipt_candidates(q='46',offset=0,identity=identity,db=db)['count']==0
    engine.dispose()
