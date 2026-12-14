import pytest
from fastapi import HTTPException
from test_bill_projects_v7141 import data, create
from app.models.group_project_v7141 import BillProjectMember
from app.react_app import bill_projects_v7141 as projects

def test_new_split_join_offers_project_invitation_but_requires_consent(data):
    db,owner,member,_,receipts,*_=data
    case,session,other=receipts[0]
    other.status='invited';db.commit()
    pid=create(data)
    projects.add_project_items(pid,{'items':[{'kind':'receipt','source_id':case.id}]},(owner,None),db)
    other.status='joined';db.flush()
    projects.invite_joined_split_participant(db,session,member.id)
    db.commit()
    assert projects.list_projects((member,None),db)['projects'][0]['membership_status']=='invited'
    with pytest.raises(HTTPException):projects.project_detail(pid,(member,None),db)
    projects.decline_project(pid,(member,None),db)
    assert projects.list_projects((member,None),db)['projects']==[]
    projects.invite_joined_split_participant(db,session,member.id)
    projects.sync_participants(pid,(owner,None),db)
    db.commit()
    assert db.query(BillProjectMember).filter_by(project_id=pid,user_id=member.id).one().status=='declined'
    with pytest.raises(HTTPException):projects.accept_project(pid,(member,None),db)

def test_accept_pending_invitation_grants_access(data):
    db,owner,member,_,receipts,*_=data
    pid=create(data)
    projects.add_project_items(pid,{'items':[{'kind':'split','source_id':receipts[0][1].id}]},(owner,None),db)
    assert projects.accept_project(pid,(member,None),db)['status']=='joined'
    assert projects.project_detail(pid,(member,None),db)['id']==pid
