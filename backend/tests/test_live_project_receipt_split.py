"""Live project receipt links preserve authoritative Split Bill shares and consent."""
from fastapi import HTTPException
import pytest
from test_bill_projects_v7141 import data, create
from app.models.split_bill_participant import SplitBillParticipant
from app.models.group_project_v7141 import BillProjectMember
from app.react_app import bill_projects_v7141 as projects

def test_receipt_uses_live_split_and_never_duplicates_allocations(data):
    db,owner,member,outsider,receipts,*_=data
    pid=create(data)
    case,session,other=receipts[0]
    other.status='invited'
    session.expected_participants_count=3
    db.commit()
    projects.add_project_items(pid,{'items':[{'kind':'receipt','source_id':case.id}]},(owner,None),db)
    def summary():
        return projects.project_detail(pid,(owner,None),db)
    first=summary()['items'][0]
    assert first['linked_receipt_source_id']==case.id
    assert first['participants_count']==1
    other.status='joined';db.commit()
    current=summary()['items'][0]
    assert current['participants_count']==2
    assert member.id in {x['user_id'] for x in current['allocations']}
    projects.sync_participants(pid,(owner,None),db)
    assert db.query(BillProjectMember).filter_by(project_id=pid,user_id=member.id).one().status=='invited'
    with pytest.raises(HTTPException):
        projects.project_detail(pid,(member,None),db)
    session.status='settled';session.tip_mode='none';db.commit()
    other.payment_status='paid';db.commit()
    result=summary()
    item=result['items'][0]
    assert len(result['items'])==1
    assert item['status']=='settled'
    assert item['total']==10.01
    assert round(sum(x['amount'] for x in item['allocations']),2)==10.01
    assert next(x for x in item['allocations'] if x['user_id']==member.id)['payment_status']=='paid'
    assert result['currencies']['RON']['bill_total']==10.01
    with pytest.raises(HTTPException) as err:
        projects.allocate_imported_receipt(pid,case.id,{'mode':'equal','participants':[{'user_id':owner.id}]},(owner,None),db)
    assert err.value.status_code==409
    other.payment_status='received';db.commit()
    assert next(x for x in summary()['items'][0]['allocations'] if x['user_id']==member.id)['payment_status']=='received'
    assert projects.remove_project_item(pid,'receipt',case.id,(owner,None),db)['removed']
    assert summary()['items']==[]

def test_multiple_splits_require_explicit_source(data):
    from app.models.split_bill_session import SplitBillSession
    db,owner,member,_,receipts,*_=data
    case,session,_=receipts[0]
    db.add(SplitBillSession(case_id=case.id,owner_user_id=owner.id,token='another-project-split',status='open',currency='RON'))
    db.commit()
    pid=create(data)
    projects.add_project_items(pid,{'items':[{'kind':'receipt','source_id':case.id}]},(owner,None),db)
    row=projects.project_detail(pid,(owner,None),db)['items'][0]
    assert row['kind']=='receipt' and row['split_conflict']
    with pytest.raises(HTTPException):
        projects.allocate_imported_receipt(pid,case.id,{'mode':'equal','participants':[{'user_id':owner.id}]},(owner,None),db)
