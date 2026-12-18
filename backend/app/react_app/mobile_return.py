"""One-use, browser-approved return to the initiating Core app, without bearer links."""
import secrets
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, update

from app.db.database import get_db
from app.models.react_session import ReactChallenge, ReactSession
from app.models.user import User
from app.react_app.auth import COOKIE, current, digest, issue, limit, secure

router=APIRouter(prefix='/api/v1/mobile')
from app.react_app.device_login import router as device_router
router.include_router(device_router)
BINDING='pruvs_mobile_binding'
PATH='/api/v1/mobile'
VALID=r'^[A-Za-z0-9_-]{43}$'
PROVIDER_FLOW='mobile-provider-v3'


class BeginVerified(BaseModel):
    email:str=Field(min_length=3,max_length=255)

def normalized_email(value):
    return str(value or '').strip().lower()

def email_proof(state,email):
    return digest('mobile-email-v2:'+state+':'+normalized_email(email))

class Approval(BaseModel):
    state:str=Field(pattern=r'^[0-9a-f]{64}$')


class Resume(Approval):
    verifier:str=Field(pattern=VALID)

class Exchange(Resume):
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

@router.post('/begin-provider')
def begin_provider(request:Request,response:Response,db=Depends(get_db)):
    # The user selects their provider identity and confirms the linked Pruvs account in the browser.
    return start_return(request,response,db,provider_flow=True)

def start_return(request,response,db,email=None,provider_flow=False):
    limit(db,request,'mobile-begin',30)
    binding=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(32)
    state=proof(binding,verifier)
    now=datetime.utcnow()
    db.execute(delete(ReactChallenge).where(ReactChallenge.purpose.in_(['mobile-init','mobile-return','mobile-return-v3']),
                                          ReactChallenge.expires_at<=now))
    db.add(ReactChallenge(id=state,purpose='mobile-init',binding_hash=state,challenge=PROVIDER_FLOW if provider_flow else (email_proof(state,email) if email else ''),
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
    if row.challenge==PROVIDER_FLOW:
        return {'matches':True,'provider_selected':True}
    return {'matches':not row.challenge or secrets.compare_digest(row.challenge,email_proof(state,user.email))}

@router.post('/approve')
def approve(body:Approval, request:Request, response:Response, identity=Depends(current),db=Depends(get_db)):
    # current checks the web session, user id and CSRF on this explicit POST.
    user,session=identity
    limit(db,request,'mobile-approve',30)
    now=datetime.utcnow()
    # For provider-selected flow only, approval can be recovered by the app's
    # original HttpOnly binding cookie + verifier even when the OS link is blocked.
    claimed=db.query(ReactChallenge).filter(
        ReactChallenge.id==body.state,ReactChallenge.purpose=='mobile-init',
        ReactChallenge.challenge==PROVIDER_FLOW,ReactChallenge.expires_at>now
    ).update({'purpose':'mobile-return-v3','user_id':user.id,
              'challenge':session.token_hash,'expires_at':now+timedelta(seconds=90)},
             synchronize_session=False)
    if claimed==1:
        db.commit()
        response.headers['Cache-Control']='no-store'
        return {'approved':True}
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
    return redeem(body,request,response,db,provider_flow=False)

@router.post('/resume')
def resume(body:Resume,request:Request,response:Response,db=Depends(get_db)):
    limit(db,request,'mobile-resume',90)
    return redeem(body,request,response,db,provider_flow=True)

def redeem(body,request,response,db,provider_flow):
    binding=request.cookies.get(BINDING,'')
    if not binding or not secrets.compare_digest(proof(binding,body.verifier),body.state):
        raise unavailable()
    now=datetime.utcnow()
    # Claim and issue share a transaction. No browser cookie or provider token
    # crosses the OS callback. Concurrent redemptions cannot both succeed.
    if provider_flow:
        pending=db.get(ReactChallenge,body.state)
        if pending and pending.purpose=='mobile-init' and pending.challenge==PROVIDER_FLOW and pending.expires_at>now:
            response.status_code=202
            response.headers['Cache-Control']='no-store'
            return {'pending':True}
    query=delete(ReactChallenge).where(
        ReactChallenge.id==body.state,
        ReactChallenge.purpose==('mobile-return-v3' if provider_flow else 'mobile-return'),
        ReactChallenge.expires_at>now)
    if not provider_flow:
        query=query.where(ReactChallenge.binding_hash==digest(body.code))
    ticket=db.execute(query.returning(ReactChallenge.user_id,ReactChallenge.challenge)).first()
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

# Protocol 4: a freshly validated provider identity returns a one-time code to
# the device that actually receives the OS callback. Unlike v3, a remote app
# cannot poll an approved browser identity into its own session. The original
# HttpOnly app binding and verifier are still required to redeem the code.
DIRECT_INIT='mobile-direct-init'
DIRECT_STARTED='mobile-direct-start'
DIRECT_READY='mobile-direct-ready'
DIRECT_OAUTH='mobile-direct-oauth'
DIRECT_DONE='mobile-direct-done'
DIRECT_FAILED='mobile-direct-failed'
APP_IDS=('io.pruvs.core','io.pruvs.core.qa')

class DirectBegin(BaseModel):
    provider:str=Field(pattern=r'^(google|linkedin|yahoo|facebook|instagram|tiktok|telegram)$')
    app:str=Field(pattern=r'^io[.]pruvs[.]core(?:[.]qa)?$')

@router.post('/begin-direct')
def begin_direct(body:DirectBegin,request:Request,response:Response,db=Depends(get_db)):
    from app.react_app.social_auth import _ensure_provider
    _ensure_provider(body.provider)
    limit(db,request,'mobile-begin',30)
    binding=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(32)
    state=proof(binding,verifier)
    now=datetime.utcnow()
    db.execute(delete(ReactChallenge).where(ReactChallenge.purpose.in_([DIRECT_INIT,DIRECT_STARTED,DIRECT_READY,DIRECT_OAUTH,DIRECT_DONE,DIRECT_FAILED]),ReactChallenge.expires_at<=now))
    db.add(ReactChallenge(id=state,purpose=DIRECT_INIT,binding_hash=state,challenge=body.provider+':'+body.app,expires_at=now+timedelta(minutes=10)))
    db.commit()
    response.set_cookie(BINDING,binding,max_age=600,httponly=True,secure=secure(),samesite='strict',path=PATH)
    response.headers['Cache-Control']='no-store'
    return {'state':state,'verifier':verifier}

def start_direct(db,provider,next_url,flow):
    from urllib.parse import urlsplit,parse_qs
    from app.react_app.social_auth import _seal
    if not isinstance(next_url,str):raise unavailable()
    dest=urlsplit(next_url)
    query=parse_qs(dest.query)
    state=query.get('state',[''])[0]
    app=query.get('app',[''])[0]
    if dest.scheme or dest.netloc or dest.fragment or dest.path!='/mobile-return' or set(query)!= {'state','app'} or any(len(v)!=1 for v in query.values()) or not re.fullmatch(r'[0-9a-f]{64}',state) or app not in APP_IDS:
        raise unavailable()
    now=datetime.utcnow()
    changed=db.query(ReactChallenge).filter_by(id=state,purpose=DIRECT_INIT,challenge=provider+':'+app).filter(ReactChallenge.expires_at>now).update({'purpose':DIRECT_STARTED},synchronize_session=False)
    if changed!=1:
        db.rollback()
        raise unavailable()
    flow['direct_mobile']={'state':state,'app':app}
    db.add(ReactChallenge(id=digest('direct-oauth:'+flow['state']),purpose=DIRECT_OAUTH,binding_hash=state,challenge=_seal(flow),expires_at=now+timedelta(minutes=10)))
    db.commit()

def read_direct(db,provider,oauth_state):
    from app.react_app.social_auth import _unseal
    if not isinstance(oauth_state,str) or not re.fullmatch(VALID,oauth_state):
        return None
    row=db.get(ReactChallenge,digest('direct-oauth:'+oauth_state))
    if not row or row.purpose!=DIRECT_OAUTH:return None
    if row.expires_at<=datetime.utcnow():raise unavailable()
    flow=_unseal(row.challenge,max_age=600)
    direct=flow.get('direct_mobile') or {}
    if flow.get('provider')!=provider or flow.get('state')!=oauth_state or direct.get('state')!=row.binding_hash or direct.get('app') not in APP_IDS or flow.get('mode')!='login':
        raise unavailable()
    return flow

def direct_page(flow,request,code=None,completed=False):
    # No provider access token, browser session, or app verifier in this page.
    # A code is usable only with the originating app's binding and verifier.
    from fastapi.responses import HTMLResponse
    from urllib.parse import urlencode
    import html,json
    direct=flow['direct_mobile']
    app,state=direct['app'],direct['state']
    if app not in APP_IDS or not re.fullmatch(r'[0-9a-f]{64}',state):raise unavailable()
    fields={'state':state}
    if code:
        if not re.fullmatch(VALID,code):raise unavailable()
        fields['code']=code
    elif completed:fields['done']='1'
    else:fields['error']='retry'
    query=urlencode(fields)
    auto=app+'://auth/complete#'+query
    if flow.get('auth_tab') is True:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(auto,status_code=303,headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
    manual=('intent://auth/complete?'+query+'#Intent;scheme='+app+';package='+app+';end') if 'android' in request.headers.get('user-agent','').lower() else auto
    ro=request.headers.get('accept-language','').lower().startswith('ro')
    title=('Autentificare finalizată' if ro else 'Sign-in complete') if code or completed else ('Autentificare întreruptă' if ro else 'Sign-in interrupted')
    description=('Deschide aplicația Pruvs pentru a continua.' if ro else 'Open the installed Pruvs app to continue.')
    label='Deschide Pruvs' if ro else 'Open Pruvs app'
    nonce=secrets.token_urlsafe(18)
    body='<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pruvs</title><body style="background:#0c1628;color:#eef4ff;font:18px system-ui;padding:24px"><h1>'+title+'</h1><p>'+description+'</p><p><a style="color:#9fc6ff" href="'+html.escape(manual,quote=True)+'">'+label+'</a></p><script nonce="'+nonce+'">location.replace('+json.dumps(auto)+')</script></body></html>'
    return HTMLResponse(body,headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; script-src 'nonce-"+nonce+"'"})

def _direct_return_code(flow):
    # Recreate the same opaque one-time code only from a validated provider
    # callback, using a distinct HMAC domain. The DB retains only its digest.
    import base64, hashlib, hmac
    from app.react_app.social_auth import _state_secret
    direct=flow['direct_mobile']
    material=('mobile-direct-return-v2:'+flow['state']+':'+direct['state']+':'+flow['provider']+':'+direct['app']).encode()
    return base64.urlsafe_b64encode(hmac.new(_state_secret(),material,hashlib.sha256).digest()).decode().rstrip('=')

def fail_direct(db, flow, request):
    """Stop duplicate callbacks from waiting on a known failed exchange."""
    direct = flow['direct_mobile']
    db.execute(update(ReactChallenge).where(
        ReactChallenge.id == direct['state'], ReactChallenge.purpose == DIRECT_STARTED,
        ReactChallenge.challenge == flow['provider'] + ':' + direct['app']
    ).values(purpose=DIRECT_FAILED))
    db.commit()
    return direct_page(flow, request)


def duplicate_direct(db,flow,request):
    # Only the already-verified flow may repeat its original return code;
    # never exchange provider credentials again.
    import time
    direct=flow['direct_mobile']
    # A browser can request the callback twice while the first request
    # exchanges its code, verifies the ID token and reads the user profile.
    # Release the DB transaction between reads. Never repeat the exchange.
    deadline = time.monotonic() + 8
    for attempt in range(19):
        row=db.get(ReactChallenge,direct['state'],populate_existing=True)
        if not row or row.expires_at<=datetime.utcnow() or row.challenge.split('|',1)[0]!=flow['provider']+':'+direct['app']:
            return direct_page(flow,request)
        if row.purpose==DIRECT_DONE:
            return direct_page(flow,request,completed=True)
        if row.purpose==DIRECT_READY:
            code=_direct_return_code(flow)
            if secrets.compare_digest(row.binding_hash,digest(code)):
                return direct_page(flow,request,code)
            return direct_page(flow,request)
        remaining = deadline - time.monotonic()
        if row.purpose != DIRECT_STARTED or remaining <= 0 or attempt == 18:
            break
        db.rollback()
        time.sleep(min(remaining, 0.25 if attempt < 4 else 0.5))
    return direct_page(flow,request)

def finish_direct(db,flow,user,request,*,pending=None):
    if (user is None) != bool(pending):raise unavailable()
    direct=flow['direct_mobile']
    code=_direct_return_code(flow)
    changed=db.query(ReactChallenge).filter_by(id=direct['state'],purpose=DIRECT_STARTED,challenge=flow['provider']+':'+direct['app']).filter(ReactChallenge.expires_at>datetime.utcnow()).update({'purpose':DIRECT_READY,
        'challenge':flow['provider']+':'+direct['app']+('|'+pending if pending else ''),
        'user_id':user.id if user else None,'binding_hash':digest(code),'expires_at':datetime.utcnow()+timedelta(seconds=90)},synchronize_session=False)
    if changed!=1:
        db.rollback()
        return direct_page(flow,request)
    db.commit()
    return direct_page(flow,request,code)

def enroll_direct(db,flow):
    # Newly selected identities still require explicit onboarding/ownership
    # confirmation. Only a verified provider callback can make this transition.
    direct=flow['direct_mobile']
    changed=db.query(ReactChallenge).filter_by(id=direct['state'],purpose=DIRECT_STARTED,challenge=flow['provider']+':'+direct['app']).filter(ReactChallenge.expires_at>datetime.utcnow()).update({'purpose':'mobile-init','challenge':PROVIDER_FLOW},synchronize_session=False)
    if changed!=1:
        db.rollback()
        raise unavailable()
    db.commit()

def direct_binding(body,request):
    binding=request.cookies.get(BINDING,'')
    if not binding or not secrets.compare_digest(proof(binding,body.verifier),body.state):raise unavailable()

@router.post('/direct-status')
def direct_status(body:Resume,request:Request,response:Response,db=Depends(get_db)):
    direct_binding(body,request)
    limit(db,request,'mobile-direct-status',90)
    row=db.get(ReactChallenge,body.state)
    if not row or row.expires_at<=datetime.utcnow():raise unavailable()
    response.headers['Cache-Control']='no-store'
    if row.purpose in (DIRECT_INIT,DIRECT_STARTED,DIRECT_READY):return {'pending':True,'return_ready':row.purpose==DIRECT_READY}
    if (row.purpose=='mobile-init' and row.challenge==PROVIDER_FLOW) or row.purpose=='mobile-return-v3':return {'enrollment':True}
    raise unavailable()

@router.post('/exchange-direct')
def exchange_direct(body:Exchange,request:Request,response:Response,db=Depends(get_db)):
    direct_binding(body,request)
    limit(db,request,'mobile-exchange',40)
    now=datetime.utcnow()
    # Do not silently overwrite an already authenticated native account.
    old=request.cookies.get(COOKIE)
    existing=db.get(ReactSession,digest(old)) if old else None
    if existing and existing.expires_at>now:raise HTTPException(409,'Already signed in. Reload Pruvs.')
    # Retain a short-lived completed marker, not a reusable credential. Keep
    # claiming and issuing in the same transaction, with unique state binding.
    ticket=db.execute(update(ReactChallenge).where(
        ReactChallenge.id==body.state,ReactChallenge.purpose==DIRECT_READY,
        ReactChallenge.binding_hash==digest(body.code),ReactChallenge.expires_at>now
    ).values(purpose=DIRECT_DONE,binding_hash=digest('used:'+body.state),
             expires_at=now+timedelta(seconds=90)).returning(ReactChallenge.user_id,ReactChallenge.challenge)).first()
    if not ticket:raise unavailable()
    if ticket.user_id is None:
        # Only the initiating device receives the pending identity. Registration
        # and linking still have to complete the ordinary verification steps.
        from app.react_app.social_auth import SIGNUP_COOKIE,_cookie,_unseal
        marker,_,sealed=ticket.challenge.partition('|')
        pending=_unseal(sealed,max_age=90)
        if pending.get('provider')!=marker.split(':')[0]:raise unavailable()
        db.execute(update(ReactChallenge).where(ReactChallenge.id==body.state).values(challenge=marker))
        db.commit()
        response.delete_cookie(BINDING,path=PATH,secure=secure(),httponly=True,samesite='strict')
        response.headers['Cache-Control']='no-store'
        _cookie(response,SIGNUP_COOKIE,sealed,900)
        return {'enrollment':'link' if pending.get('existing_only') else 'register'}
    user=db.get(User,ticket.user_id)
    if not user or user.status!='active':
        db.rollback()
        raise unavailable()
    db.execute(update(ReactChallenge).where(ReactChallenge.id==body.state,ReactChallenge.purpose==DIRECT_DONE).values(user_id=None))
    response.delete_cookie(BINDING,path=PATH,secure=secure(),httponly=True,samesite='strict')
    response.headers['Cache-Control']='no-store'
    return issue(db,user,request,response)
