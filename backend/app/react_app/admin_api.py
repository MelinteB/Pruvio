import csv
import io
import json
import secrets
import os
from datetime import datetime
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Response,Header
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import ValidationError
from sqlalchemy import inspect,Column,Integer,DateTime,String,Text
from app.db.database import get_db,Base
from app.models.user import User
from app.models.social_identity import SocialAccount
from app.models.document import Document
from app.services import admin_dashboard_service as d
from app.react_app.auth import admin,revoke_user
from app.react_app.receipt_location import attach_locations
from app.react_app.admin_reporting import activity_summary, filter_records, sort_records

router=APIRouter(prefix='/api/v1/admin')
legacy_router=APIRouter(prefix='/admin/user-controls',tags=['Admin - User Controls'])
class AdminUserAction(Base):
    __tablename__='pruvs_admin_user_actions'
    id=Column(Integer,primary_key=True)
    performed_at=Column(DateTime(timezone=True),default=datetime.utcnow,nullable=False)
    actor_id=Column(Integer,nullable=True)
    user_id=Column(Integer,nullable=False)
    action=Column(String(32),nullable=False)
    before_status=Column(String(32))
    after_status=Column(String(32))
    reason=Column(Text)

# Never export push subscriptions, pending confirmation secrets or session credentials.
d.EDITABLE['users'].discard('status')  # Status changes use audited account controls.
d.HIDDEN.update({'subscription','endpoint_hash','grant_hash','test_hash','confirmation','lease_token','csrf_hash','binding_hash','challenge','idempotency_key'})
d.SECURITY_FIELDS.update({
 'pruvs_react_sessions':{'user_id','expires_at','created_at'},
 'pruvs_react_challenges':{'purpose','user_id','expires_at'},
 'pruvs_react_rate_limits':{'count','reset_at'},
 'pruvs_push_grants':{'user_id','expires_at','active'},
 'pruvs_push_devices':{'id','user_id','label','active','confirmed_at','last_test_at','updated_at'},
 'pruvs_social_accounts': {'id','user_id','provider','display_name','connected_at','last_used_at'},
})


def model_info(entity):
    model=d.model_for(entity);pk=inspect(model).primary_key[0]
    columns=d.visible_columns(model)
    # Security records without a visible primary key are summarized only.
    return model,pk,columns

def key_value(pk,value):
    try:return pk.type.python_type(value)
    except (ValueError,TypeError):raise HTTPException(404,'Record not found.')

@router.get('/catalog')
def catalog(identity=Depends(admin),db=Depends(get_db)):
    result=[]
    for row in d.catalog(db,identity[0].id):
        model,pk,cols=model_info(row['key'])
        row['pk']=pk.name if len(inspect(model).primary_key)==1 and pk.name in [c.name for c in cols] else None
        row['fields']=[{'name':c.name,'type':str(c.type),'nullable':c.nullable,'editable':c.name in d.EDITABLE.get(row['key'],set())} for c in cols]
        result.append(row)
    return result


def filtered(db, entity, q, field, value, conditions='', include_deleted=False):
    model, pk, cols = model_info(entity)
    visible = {column.name: column for column in cols}
    query = filter_records(db.query(model), visible, q, field, value, conditions, d.convert)
    if entity == 'users' and not include_deleted:
        query = query.filter(User.status != 'deleted')
    return query, pk, cols


@router.get('/records/{entity}')
def records(entity: str, q: str = '', offset: int = Query(0, ge=0),
            field: str = '', value: str = '', include_deleted: bool = False,
            conditions: str = Query('', max_length=4000), sort: str = '',
            direction: Literal['asc', 'desc'] = 'desc', limit: int = Query(25, ge=1, le=100),
            identity=Depends(admin), db=Depends(get_db)):
    query, pk, cols = filtered(db, entity, q, field, value, conditions, include_deleted)
    ordered = sort_records(query, {column.name: column for column in cols}, pk, sort, direction)
    rows = [d.serialize(row) for row in ordered.offset(offset).limit(limit)]
    if entity == 'cases':
        attach_locations(db, rows)
    return {'total': query.count(), 'rows': rows}


@router.get('/records/{entity}/export')
def export(entity: str, q: str = '', field: str = '', value: str = '', include_deleted: bool = False,
           conditions: str = Query('', max_length=4000), sort: str = '',
           direction: Literal['asc', 'desc'] = 'desc', identity=Depends(admin), db=Depends(get_db)):
    query, pk, cols = filtered(db, entity, q, field, value, conditions, include_deleted)
    ordered = sort_records(query, {column.name: column for column in cols}, pk, sort, direction)
    if query.count() > 10000:
        raise ValueError('Narrow the filter to 10,000 records or fewer.')
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[column.name for column in cols])
    writer.writeheader()
    for row in ordered.yield_per(100):
        writer.writerow({k: ("'" + v if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')) else v)
                         for k, v in d.serialize(row).items()})
    d.add_audit(db, identity[0].id, 'react', 'export', entity, None)
    db.commit()
    return Response(output.getvalue().encode('utf-8-sig'), media_type='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="pruvs-{entity}.csv"'})


@router.get('/records/{entity}/{record_id}')
def record(entity:str,record_id:str,identity=Depends(admin),db=Depends(get_db)):
    model,pk,cols=model_info(entity)
    if len(inspect(model).primary_key)!=1 or pk.name not in [c.name for c in cols]:raise HTTPException(403,'Security record details are restricted.')
    key=key_value(pk,record_id);row=db.get(model,key)
    if not row:raise HTTPException(404,'Record not found.')
    data = d.serialize(row)
    if entity == 'cases':
        attach_locations(db, [data])
    return {'record':data,'revision':d.revision(row),'related':d.related_records(db,identity[0].id,entity,key)}

@router.patch('/records/{entity}/{record_id}')
def update(entity:str,record_id:int,body:dict,identity=Depends(admin),db=Depends(get_db)):
    try:d.update_record(db,identity[0].id,entity,record_id,body.get('changes',{}),body.get('revision',''))
    except ValidationError as exc:raise HTTPException(400,'Please check the account fields and try again.') from exc
    if entity=='users':
        u=db.get(User,record_id)
        if u and u.status!='active':revoke_user(db,u.id);db.commit()
    return {'ok':True}

@router.get('/users/{uid}/social')
def user_social_accounts(uid:int,identity=Depends(admin),db=Depends(get_db)):
    if not inspect(db.get_bind()).has_table(SocialAccount.__tablename__):
        return {'accounts': [], 'not_migrated': True}
    if not db.get(User,uid):
        raise HTTPException(404,'User not found.')
    rows=db.query(SocialAccount).filter_by(user_id=uid).order_by(SocialAccount.provider).all()
    # Provider subjects are never exposed to the admin UI.
    return {'accounts':[{'provider':r.provider,'display_name':r.display_name,
       'connected_at':r.connected_at.isoformat(),
       'last_used_at':r.last_used_at.isoformat() if r.last_used_at else None}
       for r in rows]}

@router.delete('/users/{uid}/social/{provider}')
def revoke_user_social(uid:int,provider:str,body:dict,identity=Depends(admin),db=Depends(get_db)):
    if str(body.get('confirm','')) != str(uid):
        raise HTTPException(422,'Type the user ID to confirm.')
    if not inspect(db.get_bind()).has_table(SocialAccount.__tablename__):
        raise HTTPException(503,'Social identity schema is not ready')
    target=db.query(User).filter_by(id=uid).with_for_update().first()
    if not target:
        raise HTTPException(404,'User not found.')
    row=db.query(SocialAccount).filter_by(user_id=uid,provider=provider).with_for_update().first()
    if not row:
        raise HTTPException(404,'Social identity not connected.')
    remaining=db.query(SocialAccount.id).filter(
        SocialAccount.user_id==uid,SocialAccount.id!=row.id).count()
    if target.status=='active' and not target.password_hash and remaining==0:
        raise HTTPException(409,'Block account first or set an alternative login before removing its last sign-in method.')
    db.delete(row)
    revoke_user(db,uid)
    d.add_audit(db,identity[0].id,'react','unlink_social','users',uid,['social:'+provider])
    db.add(AdminUserAction(actor_id=identity[0].id,user_id=uid,action='unlink_social',
      before_status=target.status,after_status=target.status,
      reason=str(body.get('reason',''))[:500]))
    db.commit()
    return {'ok':True,'provider':provider,'sessions_revoked':True}

@router.get('/users/{uid}/bills')
def user_bills(uid:int,offset:int=Query(0,ge=0),identity=Depends(admin),db=Depends(get_db)):
    total,rows=d.list_user_bills(db,identity[0].id,uid,offset=offset)
    return {'total':total,'rows':attach_locations(db,rows,'case_id')}

@router.get('/users/{uid}/bills/{cid}')
def user_bill(uid:int,cid:int,identity=Depends(admin),db=Depends(get_db)):
    result = d.user_bill_details(db,identity[0].id,uid,cid)
    attach_locations(db, [result['case']])
    return result

@router.post('/users/{uid}/{action}')
def user_action(uid:int,action:str,body:dict,identity=Depends(admin),db=Depends(get_db)):
    if str(body.get('confirm',''))!=str(uid):raise ValueError('Type the user ID to confirm.')
    return change_user(db,uid,action,identity[0].id,str(body.get('reason',''))[:500])

def change_user(db,uid,action,actor_id=None,reason=''):
    # Serialize administrator status changes, including last-administrator checks.
    db.query(User).filter_by(is_admin=True).order_by(User.id).with_for_update().all()
    target=db.query(User).filter_by(id=uid).with_for_update().first()
    if not target:raise HTTPException(404,'User not found.')
    if action not in ('block','unblock','delete'):raise ValueError('Invalid action.')
    if uid==actor_id:raise ValueError('You cannot block or delete your own account here.')
    if target.status=='deleted':raise ValueError('Deleted users cannot be changed.')
    if target.is_admin and action in ('block','delete') and db.query(User).filter_by(is_admin=True,status='active').count()<=1:raise ValueError('Cannot remove the last active administrator.')
    if action=='unblock' and target.status!='blocked':raise ValueError('Only blocked users can be unblocked.')
    previous=target.status
    target.status={'block':'blocked','unblock':'active','delete':'deleted'}[action]
    if action=='delete':
        # Erase external provider subject identifiers when anonymizing the user.
        # This lets the social account register again without retaining deleted identity links.
        if inspect(db.get_bind()).has_table(SocialAccount.__tablename__):
            db.query(SocialAccount).filter_by(user_id=uid).delete(synchronize_session=False)
        target.name='Deleted user';target.email=f'deleted-{uid}@pruvs.invalid';target.username=f'deleted-{uid}'
        target.username_key=f'deleted-{uid}';target.phone_number=f'deleted-{uid}';target.password_hash=None
        target.is_email_verified=False;target.is_phone_verified=False
        for key in ('payment_recipient_name','payment_iban','payment_bank_name','payment_bic','revolut_payment_link','payment_note'):setattr(target,key,None)
    revoke_user(db,uid)
    d.add_audit(db,actor_id,'react' if actor_id else 'admin-control-api',action,'users',uid,['status'])
    db.add(AdminUserAction(actor_id=actor_id,user_id=uid,action=action,before_status=previous,after_status=target.status,reason=reason))
    db.commit();return {'ok':True,'id':uid,'previous_status':previous,'status':target.status,'operation':action}


def control_key(x_pruvs_admin_key:str|None=Header(default=None)):
    expected=os.getenv('PRUVS_ADMIN_CONTROL_KEY','')
    if not expected or not x_pruvs_admin_key or not secrets.compare_digest(expected,x_pruvs_admin_key):raise HTTPException(403,'Administrator authorization required.')

@legacy_router.get('/users',dependencies=[Depends(control_key)])
def control_users(db=Depends(get_db)):
    return [{'id':u.id,'display':u.name or u.username,'email':u.email,'status':u.status,'is_admin':u.is_admin} for u in db.query(User).order_by(User.id.desc()).limit(100)]

@legacy_router.post('/users/{uid}/{action}',dependencies=[Depends(control_key)])
def control_action(uid:int,action:str,body:dict,db=Depends(get_db)):
    if action not in ('block','unblock'):raise HTTPException(404,'Unknown action.')
    return change_user(db,uid,action,reason=str(body.get('reason',''))[:500])

@legacy_router.delete('/users/{uid}',dependencies=[Depends(control_key)])
def control_delete(uid:int,body:dict|None=None,db=Depends(get_db)):
    return change_user(db,uid,'delete',reason=str((body or {}).get('reason',''))[:500])

@legacy_router.get('/audit',dependencies=[Depends(control_key)])
def control_audit(db=Depends(get_db)):
    return [d.serialize(r) for r in db.query(AdminUserAction).order_by(AdminUserAction.id.desc()).limit(250)]


@router.get('/users/{uid}/bills/{cid}/export')
def bill_export(uid:int,cid:int,identity=Depends(admin),db=Depends(get_db)):
    result=d.user_bill_details(db,identity[0].id,uid,cid)
    d.add_audit(db,identity[0].id,'react','export','cases',cid,['bill_details']);db.commit()
    return Response(json.dumps(result,default=str,indent=2),media_type='application/json',headers={'Content-Disposition':f'attachment; filename="pruvs-user-{uid}-bill-{cid}.json"'})

@router.get('/users/{uid}/bills/{cid}/documents/{did}/file')
def bill_document(uid:int,cid:int,did:int,identity=Depends(admin),db=Depends(get_db)):
    # Check both the user's bill relationship and the document's case before opening a file.
    if not d.user_bill_query(db,uid).filter_by(id=cid).first():raise HTTPException(404,'Bill not found.')
    doc=db.query(Document).filter_by(id=did,case_id=cid).first()
    from app.services.document_service import resolve_document_path
    path=resolve_document_path(doc)
    if path is None:raise HTTPException(404,'The original file is unavailable on this server.')
    d.add_audit(db,identity[0].id,'react','export','documents',did,['original_file'])
    db.commit()
    return FileResponse(path,media_type=doc.mime_type or 'application/octet-stream',
                        filename=doc.original_filename or doc.stored_filename,
                        content_disposition_type='inline',headers={'Cache-Control':'no-store'})

@router.get('/operational-overview')
def operational_overview(identity=Depends(admin),db=Depends(get_db)):
    from app.models.external_ocr_usage import ExternalOCRUsage
    from app.models.push_notification import PushEvent
    from app.models.case import Case
    now=datetime.utcnow();month=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    ocr=db.query(ExternalOCRUsage).filter(ExternalOCRUsage.created_at>=month)
    captured=db.query(Case).filter(Case.module=='split_bill',Case.created_at>=month)
    notifications=db.query(PushEvent).filter(PushEvent.created_at>=month)
    return {'month':month.strftime('%Y-%m'),'ocr_attempts':ocr.count(),
      'ocr_completed':captured.filter(Case.status.notin_(['processing','processing_failed'])).count(),
      'notification_events':notifications.count(),
      'notification_unread':notifications.filter(PushEvent.read_at.is_(None)).count(),
      'registered_users':db.query(User).filter(User.status!='deleted').count(),
      'receipts':db.query(Case).count(),
      'note':'OCR completions are processed receipt cases; attempts are external-provider log records. Notification events are not delivery confirmation.'}


@router.get('/management-overview')
def management_overview(days: Literal['7', '30', '90'] = '30', identity=Depends(admin), db=Depends(get_db)):
    from app.models.case import Case
    from app.models.expense import ExpenseReport
    from app.models.push_notification import PushEvent
    from app.models.split_bill_session import SplitBillSession

    return activity_summary(db, (User, Case, SplitBillSession, ExpenseReport, PushEvent), int(days))


@router.post('/receipts/{case_id}/location')
def assign_receipt_location(case_id:int, body:dict, identity=Depends(admin), db=Depends(get_db)):
    """Insert a missing location or explicitly correct the version shown to the admin."""
    from uuid import uuid4
    from app.models.case import Case
    from app.react_app.receipt_location import locations, parse_location, corrections_enabled
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    editing = 'previous' in body
    if editing and not corrections_enabled():
        raise HTTPException(403, 'Location corrections are disabled.')
    coords = {k:v for k,v in body.items() if k != 'previous'}
    if set(coords) != {'latitude', 'longitude'}:
        raise HTTPException(422, 'Enter both coordinates.')
    try:
        values = parse_location(json.dumps({**coords, 'source':'manual'}))
    except ValueError:
        raise HTTPException(422, 'Invalid receipt coordinates.') from None
    case = db.query(Case).filter(Case.id == case_id, Case.module == 'split_bill').with_for_update().first()
    if not case:
        raise HTTPException(404, 'Receipt not found.')
    current = db.execute(locations.select().where(locations.c.case_id == case_id).with_for_update()).first()
    values['source'] = 'admin'
    conflict = 'Location changed. Reopen this receipt before saving.'
    if editing:
        if not current or body['previous'] != dict(latitude=current.latitude, longitude=current.longitude, source=current.source):
            raise HTTPException(409, conflict)
        if (current.latitude,current.longitude) == (values['latitude'],values['longitude']):
            raise HTTPException(422, 'Change at least one coordinate.')
        db.execute(text("""
            INSERT INTO pruvs_location_history
                (id, case_id, actor_id, old_latitude, old_longitude, old_source, new_latitude, new_longitude)
            VALUES (:id, :cid, :actor, :lat, :lon, :source, :new_lat, :new_lon)
        """),dict(id=uuid4().hex,cid=case_id,actor=identity[0].id,
                 lat=current.latitude,lon=current.longitude,source=current.source,
                 new_lat=values['latitude'],new_lon=values['longitude']))
        db.execute(locations.update().where(locations.c.case_id == case_id).values(**values))
    else:
        if current:
            raise HTTPException(409, conflict)
        try:
            db.execute(locations.insert().values(case_id=case_id, **values))
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, conflict) from None
    action = 'correct_location' if editing else 'set_location'
    d.add_audit(db, identity[0].id, 'react', action, 'cases', case_id, ['latitude','longitude'])
    db.commit()
    return {'latitude':values['latitude'], 'longitude':values['longitude'], 'location_source':'admin'}
