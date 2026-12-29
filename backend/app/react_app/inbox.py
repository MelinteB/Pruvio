from datetime import datetime, timedelta
import re
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import Column,Integer,String,DateTime,and_,or_,exists
from app.db.database import Base,get_db
from app.models.push_notification import PushEvent
from app.models.split_bill_session import SplitBillSession
from app.models.split_bill_participant import SplitBillParticipant
from app.react_app.auth import current

class PruvsInboxRead(Base):
    __tablename__='pruvs_inbox_reads'
    user_id=Column(Integer,primary_key=True)
    event_id=Column(String(64),primary_key=True)
    read_at=Column(DateTime,nullable=False,default=datetime.utcnow)

router=APIRouter(prefix='/api/v1/inbox')
KINDS=('live_chat','receipt_pdf_ready','split_settled','split_reopened','reminder','bill_settled','bill_reopened','payment_marked','selection_confirmed','participant_joined','payment_received','payment_receipt_reversed','payment_withdrawn','participant_removed','project_reminder','project_chat','bill_chat')

def incoming(db,uid):
    # Includes historical v6.12 kind names. Current membership is checked on opening.
    own=exists().where(and_(SplitBillSession.owner_user_id==uid,or_(PushEvent.url=='/bill/'+SplitBillSession.token,PushEvent.url=='/split-bill/sessions/'+SplitBillSession.token+'/join',PushEvent.url=='/split-bill/sessions/'+SplitBillSession.token+'/widget-ui')))
    return db.query(PushEvent).filter(PushEvent.user_id==uid,PushEvent.kind.in_(KINDS),or_(PushEvent.kind.in_(('payment_marked','selection_confirmed','participant_joined','payment_received','payment_receipt_reversed','payment_withdrawn','participant_removed','project_reminder','project_chat','bill_chat')),~own))

def count_unread(db, uid):
    return (incoming(db, uid)
            .outerjoin(PruvsInboxRead, and_(PruvsInboxRead.user_id==uid, PruvsInboxRead.event_id==PushEvent.id))
            .filter(PruvsInboxRead.event_id.is_(None), PushEvent.read_at.is_(None)).count())

@router.get('/unread-count')
def unread_count(identity=Depends(current),db=Depends(get_db)):
    return {'unread_count': count_unread(db, identity[0].id)}

def mark(db,uid,e):
    if db.get(PruvsInboxRead,(uid,e.id)) is None:db.add(PruvsInboxRead(user_id=uid,event_id=e.id))
    e.read_at=datetime.utcnow()

def destination(db,uid,url):
    if url=='/live?tab=chats':return url
    pdf=re.fullmatch(r'/expenses/([1-9][0-9]{0,11})\?pdf=([0-9a-f]{32})',url or '')
    if pdf:
        from app.models.expense import ExpenseReport
        return url if db.query(ExpenseReport.id).filter_by(user_id=uid,id=int(pdf[1])).first() else None
    project_match = re.fullmatch(r'/projects/([1-9][0-9]{0,11})\?view=(settlement|chat)',url or '')
    if project_match:
        from app.models.group_project_v7141 import BillProjectMember
        project_id=int(project_match.group(1))
        member=db.query(BillProjectMember.id).filter(
            BillProjectMember.project_id==project_id,
            BillProjectMember.user_id==uid,
            BillProjectMember.status.in_(('owner','joined'))).first()
        return f'/projects/{project_id}?view={project_match.group(2)}' if member else None
    match=re.fullmatch(r'/(?:bill/|split-bill/sessions/)([A-Za-z0-9_-]{4,128})(?:/join|/widget-ui)?',url or '')
    if not match:return None
    s=db.query(SplitBillSession).filter_by(token=match.group(1)).first()
    if not s:return None
    from app.react_app.security_rules import joined_member
    member=joined_member(db,s.id,uid)
    return '/bill/'+s.token if member else None

def event_destination(db,uid,event):
    """Resolve the current authorized destination; preserve canonical stored bill URLs."""
    target=destination(db,uid,event.url)
    if target and event.kind=='bill_chat' and target.startswith('/bill/'):
        return target+'?view=chat'
    if target and event.kind=='reminder' and target.startswith('/bill/'):
        return target+'?view=people&payment=1'
    return target


@router.get('/chat-alerts')
def chat_alerts(identity=Depends(current),db=Depends(get_db)):
    return _live_alerts(db,identity[0].id,('project_chat','bill_chat'))


@router.get('/live-alerts')
def live_alerts(identity=Depends(current),db=Depends(get_db)):
    return _live_alerts(db,identity[0].id,('project_chat','bill_chat','reminder','project_reminder','live_chat'))


def _live_alerts(db,uid,kinds):
    """Unread recent notices scoped to the recipient and current membership."""
    rows=(incoming(db,uid).filter(PushEvent.kind.in_(kinds),PushEvent.read_at.is_(None),
             PushEvent.created_at>=datetime.utcnow()-timedelta(days=1))
          .outerjoin(PruvsInboxRead,and_(PruvsInboxRead.user_id==uid,PruvsInboxRead.event_id==PushEvent.id))
          .filter(PruvsInboxRead.event_id.is_(None))
          .order_by(PushEvent.created_at.desc(),PushEvent.id.desc()).limit(50).all())
    alerts=[]
    for event in rows:
        target=event_destination(db,uid,event)
        if target and event.kind=='reminder':
            # Do not keep prompting participants who have since reported or
            # received payment. The original notification remains in Inbox.
            token=target.split('?')[0].split('/')[-1]
            session=db.query(SplitBillSession).filter_by(token=token).first()
            participant=db.query(SplitBillParticipant).filter_by(session_id=session.id,user_id=uid,status='joined').first() if session else None
            if not participant or participant.role=='owner' or participant.payment_status in ('paid','received'):
                continue
        if target:
            alerts.append({'id':event.id,'kind':event.kind,'title':event.title,'body':event.body,'url':target})
    return {'alerts':alerts}

@router.get('')
def messages(unread:bool=False,offset:int=Query(0,ge=0),identity=Depends(current),db=Depends(get_db)):
    from app.services.push_service import is_romanian
    ro=is_romanian(identity[0])
    uid=identity[0].id;q=incoming(db,uid)
    q=q.outerjoin(PruvsInboxRead,and_(PruvsInboxRead.user_id==uid,PruvsInboxRead.event_id==PushEvent.id))
    unread_filter=and_(PruvsInboxRead.event_id.is_(None),PushEvent.read_at.is_(None))
    unread_count=count_unread(db,uid)
    if unread:q=q.filter(unread_filter)
    total=q.count();rows=q.order_by(PushEvent.created_at.desc(),PushEvent.id.desc()).offset(offset).limit(30).all()
    result=[]
    for e in rows:
        # Old releases sent an owner's own transition back to them. Hide those.
        target=destination(db,uid,e.url)
        if e.kind in ('bill_settled','bill_reopened') and target:
            s=db.query(SplitBillSession).filter_by(token=target.split('/')[-1]).first()
            if s.owner_user_id==uid:continue
        # The event belongs to this user, but past membership may have been
        # revoked. Do not expose old merchant, participant or payment details.
        has_access = bool(target)
        removed_notice = e.kind == 'participant_removed' and e.url == '/history'
        result.append({'id':e.id,
                       'title':e.title if has_access or removed_notice else ('Activitate anterioară a notei' if ro else 'Previous bill activity'),
                       'body':e.body if has_access or removed_notice else ('Această notă nu mai este disponibilă în contul tău.' if ro else 'This bill is no longer available to your account.'),
                       'kind':e.kind,'created_at':e.created_at,
                       'read':bool(e.read_at or db.get(PruvsInboxRead,(uid,e.id))),
                       'can_open':has_access})
    return {'rows':result,'total':total,'unread_count':unread_count}

@router.post('/read-all')
def read_all(identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id
    for e in incoming(db,uid).all():mark(db,uid,e)
    db.commit();return {'ok':True}

@router.post('/{eid}/read')
def read_one(eid:str,body:dict,identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id;e=incoming(db,uid).filter(PushEvent.id==eid).first()
    if not e:raise HTTPException(404,'Message not found.')
    if body.get('read',True):mark(db,uid,e)
    else:
        e.read_at=None;row=db.get(PruvsInboxRead,(uid,eid))
        if row:db.delete(row)
    db.commit();return {'ok':True}
