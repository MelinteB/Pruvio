from datetime import datetime
import pytest
from fastapi import HTTPException
from test_bill_projects_v7141 import data, create
from app.models.history_visibility import HistoryVisibility
from app.react_app import bill_projects_v7141 as projects
from app.react_app.api import invitation, join, renew_bill_invitation

def test_removed_receipt_marks_linked_split_without_losing_amounts(data):
    db,owner,member,_,receipts,*_=data
    case,session,_=receipts[0]
    pid=create(data)
    projects.add_project_items(pid,{'items':[{'kind':'receipt','source_id':case.id}]},(owner,None),db)
    db.add(HistoryVisibility(user_id=owner.id,kind='receipt',source_id=case.id,state='removed'))
    db.commit()
    detail=projects.project_detail(pid,(owner,None),db)
    row=detail['items'][0]
    assert row['source_removed'] and not row['readable_by_me'] and row['token'] is None
    assert detail['currencies']['RON']['bill_total']==10.01
    with pytest.raises(HTTPException):invitation(session.token,(member,None),db)
    with pytest.raises(HTTPException):join(session.token,(member,None),db)
    with pytest.raises(HTTPException):renew_bill_invitation(session.token,(owner,None),db)
    db.query(HistoryVisibility).filter_by(user_id=owner.id,kind='receipt',source_id=case.id).one().state='active'
    db.commit()
    assert projects.project_detail(pid,(owner,None),db)['items'][0]['readable_by_me']
