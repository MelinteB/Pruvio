from datetime import datetime
import json
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.db.database import Base
from app.models.external_ocr_request import ExternalOCRRequest
from app.models.history_visibility import HistoryVisibility
from app.react_app import api, bill_service as service


@pytest.fixture
def library():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for i in range(1, 39):
            owner = 1 if i != 2 else 2
            db.add(api.Case(id=i,user_id=owner,created_at=datetime(2026,1,1)))
            db.add(api.SplitBillSession(id=i,case_id=i,owner_user_id=owner,token=str(i),
                    status='closed' if i==2 else 'open',currency='EUR' if i==2 else 'RON',
                    tip_mode='percent' if i==3 else 'fixed',tip_value=5.01,created_at=datetime(2026,1,1)))
            db.add(api.SplitBillParticipant(id=i,session_id=i,user_id=1,role='owner' if i!=2 else 'participant',
                    display_name='Ana',participant_token=str(i),status='removed' if i==38 else 'joined',
                    payment_status='paid' if i==2 else 'unpaid'))
            db.add(api.SplitBillParticipant(id=i+100,session_id=i,user_id=2,role='participant' if i!=2 else 'owner',
                    display_name='Dan',participant_token=str(i+100),status='joined'))
            name = 'Other' if i==36 else '  Cafe   Nord' if i%2 else 'CAFE NORD'
            db.add(ExternalOCRRequest(case_id=i,document_id=i,reason='test',
                    external_result_json=json.dumps(dict(merchant_name=name,currency='RON'))))
            db.add(service.ReceiptItem(id=i,case_id=i,document_id=i,name='Test',quantity=1,total_price=10,currency='RON'))
            db.add(service.SplitBillItemAssignment(session_id=i,participant_id=i,receipt_item_id=i,amount=10))
        db.add(HistoryVisibility(user_id=1,kind='bill',source_id=37,state='archived'))
        db.commit()
        yield db


def test_groups_and_permissions(library):
    db = library
    def load(**kw):
        return api.bill_management(identity=(SimpleNamespace(id=1),),db=db,layout='groups',**dict({'offset':0},**kw))
    statements=[]
    event.listen(db.bind,'before_cursor_execute',lambda *args:statements.append(args[2]))
    groups=load()['groups']
    assert len(groups)==2 and len(statements)<=4
    assert not any('split_bill_item_assignments' in s for s in statements)
    cafe=groups[1]
    assert cafe['count']==35 and cafe['totals']=={'RON':'340.0','EUR':'10.0'}
    assert load(page_size=1,offset=1)['groups']==[cafe]
    assert load(origin='received',merchant='nord',status='settled')['groups'][0]['count']==1
    assert load(view='archived')['groups'][0]['count']==1
    assert load(view='removed')['groups']==[]
    assert load(group_key='invalid')['bills']==[]
    statements.clear()
    rows=load(group_key=cafe['key'],offset=20)['bills']
    assert len(rows)==15 and len(statements)<=7
    assert rows[-2]['payment_status']=='paid' and not rows[-2]['source_owned']
    for row in rows:
        full=service.get_split_bill_session_summary(db,db.get(api.SplitBillSession,row['session_id']),ensure_translations=False)
        assert row['my_total']==next(p['total'] for p in full['participants'] if p['user_id']==1)
        assert row['bill_total']==full['bill_total'] and row['remaining_total']==full['remaining_total']
    with pytest.raises(api.HTTPException):
        load(page_size=21)


def test_compact_history(library):
    args=dict(offset=0,identity=(SimpleNamespace(id=1),),db=library)
    full=api.history(**args)
    result=api.history(**args,compact=True)
    assert result['group_order']==full['group_order']
    assert {b["session_id"]:b["my_total"] for b in result["bills"]}=={b["session_id"]:b["my_total"] for b in full["bills"]}
    assert all('items' not in r for r in result['receipts'])
    assert all('participant_token' not in b for b in result['bills'])


def test_workspace_only_reports_owner_confirmation_after_acknowledgement(library,monkeypatch):
    from app.react_app import events, payment_confirmation
    db=library
    session=db.get(api.SplitBillSession,2)
    monkeypatch.setattr(events,'enqueue_payment_confirmation',lambda *args:None)
    def status():
        args=dict(identity=(SimpleNamespace(id=1),),db=db,layout='groups',offset=0,origin='received')
        key=api.bill_management(**args)['groups'][0]['key']
        return api.bill_management(**args,group_key=key)['bills'][0]['payment_status']
    assert status()=='paid'
    with pytest.raises(PermissionError):
        payment_confirmation.acknowledge(db,session,2,1)
    assert status()=='paid'
    assert payment_confirmation.acknowledge(db,session,2,2)
    assert status()=='received'
    assert not payment_confirmation.acknowledge(db,session,2,2)
    assert payment_confirmation.acknowledge(db,session,2,2,reverse=True)
    assert status()=='paid'


def test_merchant_labels_select_latest_only(library,monkeypatch):
    from app.react_app import receipt_labels as labels
    db=library
    for i in range(6):
        db.add(ExternalOCRRequest(case_id=1,document_id=1,reason='test',
               external_result_json=json.dumps(dict(merchant_name=f'Updated {i}'))))
    db.commit()
    parsed=[]
    original=labels._parse_ocr_metadata
    def parse(row):
        parsed.append(row.id)
        return original(row)
    monkeypatch.setattr(labels,'_parse_ocr_metadata',parse)
    result=labels.receipt_labels(db,[1,2,999])
    assert result[1]=='Updated 5'
    assert result[2]=='CAFE NORD'
    assert result[999]=='Receipt #999'
    assert len(parsed)==2
