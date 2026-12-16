"""One-use, browser-approved return to the initiating Core app, without bearer links."""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete

from app.db.database import get_db
from app.models.react_session import ReactChallenge, ReactSession
from app.models.user import User
from app.react_app.auth import COOKIE, current, digest, issue, limit, secure

router=APIRouter(prefix='/api/v1/mobile')
BINDING='pruvs_mobile_binding'
PATH='/api/v1/mobile'
VALID=r'^[A-Za-z0-9_-]{43}$'


class BeginVerified(BaseModel):
    email:str=Field(min_length=3,max_length=255)

def normalized_email(value):
    return str(value or '').strip().lower()

def email_proof(state,email):
    return digest('mobile-email-v2:'+state+':'+normalized_email(email))

class Approval(BaseModel):
    state:str=Field(pattern=r'^[0-9a-f]{64}$')


class Exchange(Approval):
    verifier:str=Field(pattern=VALID)
    code:str=Field(pattern=VALID)


def proof(binding,verifier):
    return digest('mobile-v1:'+binding+':'+verifier)


def unavailable():
    return HTTPException(400,'Return to Pruvs and start sign-in again.')


@router.post('/begin')
def begin(request:Request,response:Response,db=Depends(get_db)):
    return start_return(request,response,db)

@router.post('/begin-verified')
def begin_verified(body:BeginVerified,request:Request,response:Response,db=Depends(get_db)):
    email=normalized_email(body.email)
    if '@' not in email or any(c.isspace() for c in email):
        raise HTTPException(422,'Enter your Pruvs account email.')
    return start_return(request,response,db,email)

def start_return(request,response,db,email=None):
    limit(db,request,'mobile-begin',30)
    binding=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(32)
    state=proof(binding,verifier)
    now=datetime.utcnow()
    db.execute(delete(ReactChallenge).where(ReactChallenge.purpose.in_(['mobile-init','mobile-return']),
                                          ReactChallenge.expires_at<=now))
    db.add(ReactChallenge(id=state,purpose='mobile-init',binding_hash=state,challenge=email_proof(state,email) if email else '',
                          expires_at=now+timedelta(minutes=10)))
    db.commit()
    response.set_cookie(BINDING,binding,max_age=600,httponly=True,secure=secure(),samesite='strict',path=PATH)
    response.headers['Cache-Control']='no-store'
    return {'state':state,'verifier':verifier}


@router.get('/check')
def check(state:str,identity=Depends(current),db=Depends(get_db)):
    user,_=identity
    if len(state)!=64:raise unavailable()
    row=db.get(ReactChallenge,state)
    if not row or row.purpose!='mobile-init' or row.expires_at<=datetime.utcnow():
        raise unavailable()
    return {'matches':not row.challenge or secrets.compare_digest(row.challenge,email_proof(state,user.email))}

@router.post('/approve')
def approve(body:Approval, request:Request, response:Response, identity=Depends(current),db=Depends(get_db)):
    # current checks the web session, user id and CSRF on this explicit POST.
    user,session=identity
    limit(db,request,'mobile-approve',30)
    now=datetime.utcnow()
    code=secrets.token_urlsafe(32)
    changed=db.query(ReactChallenge).filter(
        ReactChallenge.id==body.state,ReactChallenge.purpose=='mobile-init',
        ReactChallenge.expires_at>now).filter(
        (ReactChallenge.challenge=='') | (ReactChallenge.challenge==email_proof(body.state,user.email))
    ).update({
            'purpose':'mobile-return','user_id':user.id,'challenge':session.token_hash,
            'binding_hash':digest(code),'expires_at':now+timedelta(seconds=90)
        },synchronize_session=False)
    if changed!=1:
        db.rollback()
        raise unavailable()
    db.commit()
    response.headers['Cache-Control']='no-store'
    return {'code':code}


@router.post('/exchange')
def exchange(body:Exchange,request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'mobile-exchange',40)
    binding=request.cookies.get(BINDING,'')
    if not binding or not secrets.compare_digest(proof(binding,body.verifier),body.state):
        raise unavailable()
    now=datetime.utcnow()
    # Claim and issue share a transaction. No browser cookie or provider token
    # crosses the OS callback. Concurrent redemptions cannot both succeed.
    ticket=db.execute(delete(ReactChallenge).where(
        ReactChallenge.id==body.state,ReactChallenge.purpose=='mobile-return',
        ReactChallenge.binding_hash==digest(body.code),ReactChallenge.expires_at>now
    ).returning(ReactChallenge.user_id,ReactChallenge.challenge)).first()
    if not ticket:raise unavailable()
    source=db.get(ReactSession,ticket.challenge)
    user=db.get(User,ticket.user_id)
    if not source or source.user_id!=ticket.user_id or source.expires_at<=now or not user or user.status!='active':
        db.rollback()
        raise unavailable()
    previous=request.cookies.get(COOKIE)
    existing=db.get(ReactSession,digest(previous)) if previous else None
    if existing and existing.expires_at>now:
        db.rollback()
        raise HTTPException(409,'Already signed in. Reload Pruvs.')
    response.delete_cookie(BINDING,path=PATH,secure=secure(),httponly=True,samesite='strict')
    response.headers['Cache-Control']='no-store'
    return issue(db,user,request,response)
