"""Keep only a short-lived, account-bound proof after a failed scan."""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from app.models.react_session import ReactChallenge
from app.models.external_ocr_request import ExternalOCRRequest
from app.models.receipt_item import ReceiptItem
from app.services.receipt_recovery import reviewed_rows, cents

PURPOSE = 'receipt_review'


def offer_review(db, uid, data, result):
    total = result.get('receipt_total')
    if not total or cents(total) <= 0:
        return None
    from app.services.receipt_checks import checked_rows
    from app.services.receipt_vision import second_read, _mark
    proposal = checked_rows(result.get('_receipt_columns'), total, result.get('currency') or '—')
    if proposal:
        proposal = _mark(result,proposal)
        source = 'printed'
    else:
        proposal = second_read(data, result)
        source = 'vision'
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    key = secrets.token_hex(24)
    meta = {k: result.get(k) for k in ('merchant_name','receipt_total','currency','receipt_identity')}
    meta['discount_detected'] = bool(result.get('discount_detected'))
    if proposal:
        meta['review_source'] = source
        meta['discount_detected'] |= any(row['total_price'] < 0 for row in proposal)
    meta['currency'] = meta['currency'] or 'RON'
    db.query(ReactChallenge).filter(ReactChallenge.purpose == PURPOSE,
                                    ReactChallenge.expires_at <= now).delete(synchronize_session=False)
    db.add(ReactChallenge(id=key, purpose=PURPOSE, user_id=uid,
                          binding_hash=hashlib.sha256(data).hexdigest(),
                          challenge=json.dumps(meta, default=str),
                          expires_at=now + timedelta(minutes=30)))
    db.commit()
    items = [{k: row.get(k) for k in ('name','quantity','unit_price','total_price')}
             for row in (result.get('items') or [])[:300]]
    draft = dict(token=key, total=total, currency=meta['currency'], items=proposal or items,
                 discount_detected=meta['discount_detected'])
    if proposal:
        draft['review_source'] = source
        draft['azure_items'] = items
    return draft


def save_review(db, uid, data, document, payload):
    if len(payload) > 250000:
        raise HTTPException(413, 'Review is too large.')
    try:
        review = json.loads(payload)
    except (ValueError, RecursionError):
        raise HTTPException(422, 'Invalid receipt review.') from None
    if not isinstance(review, dict) or not isinstance(review.get('token'), str):
        raise HTTPException(422, 'Invalid receipt review.')
    proof = db.query(ReactChallenge).filter_by(
        id=review['token'], user_id=uid, purpose=PURPOSE,
        binding_hash=hashlib.sha256(data).hexdigest()).with_for_update().first()
    if not proof or proof.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(409, 'Review expired or photo changed. Scan again.')
    meta = json.loads(proof.challenge)
    total = meta['receipt_total']
    try:
        rows = reviewed_rows(review.get('items'), total, meta['currency'])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    ids = dict(document_id=document.id, case_id=document.case_id)
    for row in rows:
        db.add(ReceiptItem(**ids, **row, selected_by_user=False))
    document.document_type = 'receipt'
    document.ocr_text = '\n'.join(f"{r['name']} {r['total_price']:.2f}" for r in rows)
    audit = dict(provider_result=meta, validation=dict(status='manually_reviewed',
                 items_total=total, receipt_total=total, signed_difference=0))
    db.add(ExternalOCRRequest(**ids, reason=PURPOSE, preferred_provider='manual',
                              provider_status='completed', external_result_json=json.dumps(audit)))
    db.delete(proof)
    db.flush()
    return dict(**meta, is_valid=True, items_count=len(rows), validation_status='manually_reviewed')
