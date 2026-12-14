from datetime import datetime
import pytest
from test_bill_projects_v7141 import data, create
from app.models.group_project_v7141 import BillProjectMember
from app.models.push_notification import PushEvent
from app.react_app import bill_projects_v7141 as projects, inbox

def test_chat_alerts_are_recipient_localized_and_membership_scoped(data,monkeypatch):
    db,owner,member,outsider,*_=data
    pid=create(data)
    member.preferred_language='ro'
    db.add(BillProjectMember(project_id=pid,user_id=member.id,status='joined',joined_at=datetime.utcnow()))
    db.add(BillProjectMember(project_id=pid,user_id=outsider.id,status='invited'))
    db.commit()
    monkeypatch.setattr(projects,'limit',lambda *a,**kw:None)
    projects.send_project_chat(pid,{'text':'Private message content'},None,(owner,None),db)
    event=db.query(PushEvent).filter_by(kind='project_chat').one()
    assert event.user_id==member.id
    assert event.title.startswith('Mesaj nou')
    assert 'Private message content' not in event.body
    alerts=inbox.chat_alerts((member,None),db)['alerts']
    assert alerts[0]['url']==f'/projects/{pid}?view=chat'
    assert inbox.chat_alerts((owner,None),db)['alerts']==[]
    assert inbox.chat_alerts((outsider,None),db)['alerts']==[]
    inbox.read_one(event.id,{'read':True},(member,None),db)
    assert inbox.chat_alerts((member,None),db)['alerts']==[]
    inbox.read_one(event.id,{'read':False},(member,None),db)
    db.query(BillProjectMember).filter_by(project_id=pid,user_id=member.id).one().status='declined'
    db.commit()
    assert inbox.chat_alerts((member,None),db)['alerts']==[]
    assert inbox.destination(db,member.id,event.url) is None
