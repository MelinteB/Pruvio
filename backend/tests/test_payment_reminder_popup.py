from test_bill_projects_v7141 import data
from app.models.push_notification import PushEvent
from app.react_app import inbox, events
from app.react_app.api import notification_target

def test_localized_payment_reminder_routes_to_payment_options(data):
    db,owner,participant,outsider,receipts,*_=data
    case,session,other=receipts[0]
    participant.preferred_language='ro';owner.preferred_language='en'
    session.status='settled'
    db.commit()
    events.enqueue_reminder(db,session,other)
    db.commit()
    event=db.query(PushEvent).filter_by(kind='reminder',user_id=participant.id).one()
    assert event.title.startswith('Memento plată')
    assert event.url==f'/bill/{session.token}'
    target=event.url+'?view=people&payment=1'
    assert inbox.live_alerts((participant,None),db)['alerts'][0]['url']==target
    assert inbox.live_alerts((owner,None),db)['alerts']==[]
    assert inbox.live_alerts((outsider,None),db)['alerts']==[]
    assert inbox.event_destination(db,outsider.id,event) is None
    assert notification_target(event.id,(participant,None),db)['url']==target
    assert inbox.live_alerts((participant,None),db)['alerts']==[]

def test_open_bill_reminder_and_paid_or_removed_participant(data):
    db,owner,participant,outsider,receipts,*_=data
    case,session,other=receipts[0]
    participant.preferred_language='en'
    session.status='open';db.commit()
    events.enqueue_reminder(db,session,other);db.commit()
    event=db.query(PushEvent).filter_by(kind='reminder',user_id=participant.id).one()
    assert 'Payment becomes available when the owner closes the bill' in event.body
    assert len(inbox.live_alerts((participant,None),db)['alerts'])==1
    other.payment_status='paid';db.commit()
    assert inbox.live_alerts((participant,None),db)['alerts']==[]
    other.payment_status='unpaid';other.status='removed';db.commit()
    assert inbox.live_alerts((participant,None),db)['alerts']==[]
