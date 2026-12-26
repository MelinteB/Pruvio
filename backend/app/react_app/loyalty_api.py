"""Pruvs customer-facing Rewards API; authenticated and same-origin only."""
from fastapi import APIRouter, Depends, Query, HTTPException, Response
from pydantic import BaseModel, Field
from decimal import Decimal, InvalidOperation
import os
from app.react_app.auth import current
from app.db.database import get_db
from app.models.case import Case
from app.services import standalone_app_service as receipts
from app.react_app.loyalty_gateway import call_business, config, enabled, receipt_proof, pseudonym

router = APIRouter(prefix='/api/v1/loyalty', tags=['Rewards'])

@router.get('/status')
def status(identity=Depends(current)):
    # Policy lives outside the OCR/import path and always uses authenticated Core identity.
    from app.react_app.loyalty_pilot_access_v7158 import receipt_status
    return {**receipt_status(identity[0].id),'discovery_page_enabled':True}

@router.get('/offers')
def offers(latitude:float|None=Query(None,ge=-90,le=90),
           longitude:float|None=Query(None,ge=-180,le=180),
           radius_km:float=Query(10,gt=0,le=50),identity=Depends(current)):
    if (latitude is None) != (longitude is None):
        raise HTTPException(422,'Both latitude and longitude are required.')
    params = {'radius_km': radius_km}
    if latitude is not None:
        params.update(latitude=latitude,longitude=longitude)
    return call_business('/v1/discover', params=params)

@router.get('/discovery-page')
def discovery_page(offset:int=Query(0,ge=0),city:str=Query('',max_length=80),
                   program_id:str=Query('',max_length=36),latitude:float|None=Query(None,ge=-90,le=90),
                   longitude:float|None=Query(None,ge=-180,le=180),radius_km:float=Query(10,gt=0,le=50),
                   identity=Depends(current)):
    if (latitude is None)!=(longitude is None):raise HTTPException(422,'Both coordinates required.')
    params={'offset':offset,'city':city,'program_id':program_id,'radius_km':radius_km}
    if latitude is not None:params.update(latitude=latitude,longitude=longitude)
    return call_business('/v1/discover/page',params=params)

@router.post('/programs/{program_id}/join')
def join(program_id:str,identity=Depends(current)):
    from uuid import UUID
    try: program_id=str(UUID(program_id))
    except (ValueError,AttributeError): raise HTTPException(422, 'Invalid program ID.') from None
    return call_business('/v1/customer/programs/'+program_id+'/join', method='POST', user_id=identity[0].id)

class LeaveProgramIn(BaseModel):
    confirm_forfeit: bool = False

@router.post('/programs/{program_id}/leave')
def leave(program_id:str,payload:LeaveProgramIn|None=None,identity=Depends(current)):
    from uuid import UUID
    try:program_id=str(UUID(program_id))
    except (ValueError,AttributeError):raise HTTPException(422,'Invalid program ID.') from None
    return call_business('/v1/customer/programs/'+program_id+'/leave',method='POST',
                         user_id=identity[0].id,body=payload.model_dump() if payload else None)

@router.get('/memberships')
def memberships(identity=Depends(current)):
    # Memberships are safe to read even when the newer reconciliation schema is pending.
    return call_business('/v1/customer/memberships', user_id=identity[0].id)

@router.get('/wallet')
def wallet(identity=Depends(current)):
    return call_business('/v1/customer/wallet', user_id=identity[0].id)

@router.get('/voucher-purchases')
def voucher_purchases(offset:int=Query(0,ge=0),identity=Depends(current)):
    return call_business('/v1/customer/voucher-purchases',user_id=identity[0].id,params={'offset':offset})

@router.get('/redemptions')
def redemptions(identity=Depends(current)):
    return call_business('/v1/customer/redemptions',user_id=identity[0].id)

@router.post('/rewards/{reward_id}/reserve')
def reserve(reward_id:str,identity=Depends(current)):
    from uuid import UUID
    try: reward_id=str(UUID(reward_id))
    except (ValueError,AttributeError): raise HTTPException(422, 'Invalid reward ID.') from None
    return call_business('/v1/customer/rewards/'+reward_id+'/reserve',method='POST',user_id=identity[0].id)

@router.get('/receipts')
def receipt_candidates(identity=Depends(current),db=Depends(get_db)):
    return _receipt_candidates(identity,db)

@router.get('/receipts/search')
def search_receipt_candidates(q:str=Query('',max_length=120),offset:int=Query(0,ge=0),
                              identity=Depends(current),db=Depends(get_db)):
    return _receipt_candidates(identity,db,search=q,offset=offset,paged=True)

def _receipt_candidates(identity,db,*,search='',offset=0,paged=False):
    # View-only listing: no proof issuance from OCR merchant names.
    _url,bridge_secret=config()  # fail closed when Rewards are unavailable
    uid = identity[0].id
    from app.react_app.bill_library import previews
    owned=db.query(Case).filter_by(user_id=uid).order_by(Case.created_at.desc(),Case.id.desc())
    total=None
    search=search.strip().casefold()
    if paged and search:
        from app.react_app.bill_library import batches
        from app.react_app.receipt_labels import receipt_labels
        ids=[row[0] for row in owned.with_entities(Case.id).all()]
        matches=[]
        for batch in batches(ids):
            labels=receipt_labels(db,batch)
            matches.extend(cid for cid in batch if search in labels[cid].casefold() or search==str(cid))
        total=len(matches)
        cases=owned.filter(Case.id.in_(matches[offset:offset+20])).all()
    else:
        if paged:total=owned.order_by(None).count()
        cases=owned.offset(offset).limit(20).all()
    summaries = previews(db,cases)
    result = []
    for case in cases:
        data = summaries[case.id]
        result.append({'case_id':case.id,
                       'merchant_name':str(data.get('merchant_name') or 'Unknown merchant')[:160],
                       'receipt_total':data.get('receipt_total'),
                       'currency':data.get('currency'),
                       'storage_mode': data.get('storage_mode'),
                       'matched_to_store':False,
                       'receipt_ref':pseudonym(bridge_secret,'receipt-v1',f'{uid}:{case.id}')})
    return {'receipts':result,'claiming_available':False,
            **({'count':total,'next_offset':offset+len(result) if offset+len(result)<total else None} if paged else {}),
            'message':'A merchant/POS receipt reference must be verified before earning loyalty rewards.'}


@router.get('/promotions')
def promotions(response:Response, limit:int=Query(12,ge=1,le=30), identity=Depends(current),
               surface:str='default'):
    # Explicit no-store: a paused merchant campaign must not remain visible
    # from an intermediary or browser cache on the authenticated customer feed.
    response.headers['Cache-Control']='private, no-store, max-age=0'
    if surface not in ('default','home'):raise HTTPException(422,'Invalid promotion surface')
    params={'limit':limit}
    if surface=='home':params['surface']='home'
    return call_business('/v1/promotions',params=params)

@router.get('/places/{place_id}')
def merchant_place_details(place_id:str,identity=Depends(current)):
    # Scoped bridge token; never expose the server Google Places key to Core.
    if len(place_id)>255 or not place_id.replace('_','').replace('-','').isalnum():
        raise HTTPException(422,'Invalid place identifier.')
    return call_business('/v1/customer/places/'+place_id,user_id=identity[0].id)


class ReceiptClaimIn(BaseModel):
    program_id: str=Field(min_length=36,max_length=36)
    code: str=Field(min_length=24,max_length=24,pattern=r'^[A-Fa-f0-9]{24}$')

@router.post('/receipts/{case_id}/claim',status_code=201)
def claim_receipt(case_id:int, payload:ReceiptClaimIn, identity=Depends(current), db=Depends(get_db)):
    if not enabled() or os.getenv('PRUVS_LOYALTY_RECEIPT_CLAIMS_ENABLED','false').lower()!='true':
        raise HTTPException(503,'Receipt pilot is not enabled.')
    if os.getenv('PRUVS_LOYALTY_RECEIPT_V06_ENABLED','false').lower()=='true':
        raise HTTPException(409,'Use the updated secure receipt submission flow')
    from uuid import UUID
    try: program_id=str(UUID(payload.program_id))
    except (ValueError,AttributeError):raise HTTPException(422,'Invalid program') from None
    uid=identity[0].id
    case=db.get(Case,case_id)
    if not case or case.user_id!=uid:raise HTTPException(404,'Receipt not found')
    if case.status in ('failed','processing_failed','processing','pending'):
        raise HTTPException(422,'Receipt processing is not complete')
    detail=receipts.get_receipt_view(db,case.id,user_id=uid,ensure_translations=False)
    currency=str(detail.get('currency') or '').upper()
    if currency!='RON':raise HTTPException(422,'Only RON receipts supported for this pilot')
    try:
        amount=Decimal(str(detail.get('receipt_total')))
        if not amount.is_finite() or amount<=0 or amount*100!=(amount*100).to_integral_value():
            raise ValueError()
        minor=int(amount*100)
        if minor>10000000:raise ValueError()
    except (TypeError,ValueError,InvalidOperation):
        raise HTTPException(422,'Receipt total is missing or invalid') from None
    preview=call_business('/v1/customer/pilot/purchases/preview',user_id=uid,method='POST',
                          body={'program_id':program_id,'code':payload.code.upper()})
    if preview.get('amount_minor')!=minor or preview.get('currency')!=currency:
        raise HTTPException(422,'Receipt total does not match the merchant purchase code')
    store_id=preview.get('store_id')
    if not isinstance(store_id,str) or not store_id:raise HTTPException(502,'Merchant verification unavailable')
    _url,secret=config()
    proof=receipt_proof(secret,uid,case_id,store_id,minor,currency)
    return call_business('/v1/customer/pilot/claims',user_id=uid,method='POST',
                         body={'program_id':program_id,'code':payload.code.upper(),'receipt_proof':proof})

from app.react_app.loyalty_v06 import router as v06_router
router.include_router(v06_router)
