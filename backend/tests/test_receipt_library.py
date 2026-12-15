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
