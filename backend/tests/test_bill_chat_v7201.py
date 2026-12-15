from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from test_bill_projects_v7141 import data
from app.react_app import api,inbox
from app.models.push_notification import PushEvent

def test_bill_chat_membership_notifications_and_removal(data,monkeypatch):
    db,owner,participant,outsider,receipts,*_=data
    _,session,member=receipts[0]
    _,second,_=receipts[1]
    monkeypatch.setattr(api,'limit',lambda *a,**kw:None)
    participant.preferred_language='ro'
    db.commit()
    with pytest.raises(HTTPException):api.bill_chat(session.token,(outsider,None),db)
    with pytest.raises(HTTPException):api.send_bill_chat(session.token,{'text':'No'},None,(outsider,None),db)
    api.send_bill_chat(session.token,{'text':'Private message'},None,(owner,None),db)
    assert api.bill_chat(session.token,(participant,None),db)['messages'][0]['text']=='Private message'
    assert api.bill_chat(second.token,(participant,None),db)['messages']==[]
    event=db.query(PushEvent).filter_by(kind='bill_chat').one()
    assert event.user_id==participant.id
    assert event.title.startswith('Mesaj nou')
    assert 'Private message' not in event.body
    assert inbox.live_alerts((participant,None),db)['alerts'][0]['url']==f'/bill/{session.token}?view=chat'
    assert inbox.live_alerts((owner,None),db)['alerts']==[]
    with pytest.raises(HTTPException):api.send_bill_chat(session.token,{'text':'Again'},None,(owner,None),db)
    member.status='removed';db.commit()
    with pytest.raises(HTTPException):api.bill_chat(session.token,(participant,None),db)
    assert inbox.live_alerts((participant,None),db)['alerts']==[]
