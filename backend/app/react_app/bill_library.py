"""Read-only projections. Callers authorize membership and visibility before grouping."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from sqlalchemy import and_, func, null
from app.models.history_visibility import HistoryVisibility
from app.models.external_ocr_request import ExternalOCRRequest
from app.models.document import Document
from app.services.standalone_app_service import _parse_ocr_metadata
from app.react_app import bill_service as bills
from app.react_app.receipt_labels import receipt_labels


def batches(ids):
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), 200):
        yield ids[start:start + 200]


def prices(db, ids):
    item = bills.ReceiptItem
    totals, currencies = defaultdict(list), {}
    for batch in batches(ids):
        for cid, value, currency in db.query(item.case_id, item.total_price, item.currency).filter(
                item.case_id.in_(batch)).order_by(item.id):
            totals[cid].append(float(value or 0))
            currencies.setdefault(cid, currency)
    return {cid: round(sum(values), 2) for cid, values in totals.items()}, currencies


def previews(db, cases):
    ids = [c.id for c in cases]
    if not ids:
        return {}
    totals, currencies = prices(db, ids)
    # Match the most recent saved OCR result and document. Never request OCR or translation.
    o = ExternalOCRRequest
    rank = func.row_number().over(partition_by=o.case_id, order_by=(o.created_at.desc(), o.id.desc()))
    latest = db.query(o.id, rank.label('n')).filter(o.case_id.in_(ids)).subquery()
    meta = {r.case_id: _parse_ocr_metadata(r) for r in db.query(o).join(latest, o.id == latest.c.id)
            .filter(latest.c.n == 1)}
    names = {}
    for cid, name in db.query(Document.case_id, Document.original_filename).filter(
            Document.case_id.in_(ids)).order_by(Document.id.desc()):
        names.setdefault(cid, name)
    result = {}
    for c in cases:
        m = meta.get(c.id, {})
        value = m.get('receipt_total')
        result[c.id] = dict(case_id=c.id, status=c.status, original_filename=names.get(c.id),
                            merchant_name=m.get('merchant_name') or 'Receipt',
                            scan_date=c.created_at.isoformat() if c.created_at else None,
                            calculated_total=totals.get(c.id, 0),
                            receipt_total=float(value or 0) if value is not None else totals.get(c.id, 0),
                            currency=m.get('currency') or currencies.get(c.id) or '—')
    return result


def rows(db, sessions, uid, labels):
    """Only materialize the current page. No contact details, owner banking data or item trees."""
    if not sessions:
        return []
    p, a = bills.SplitBillParticipant, bills.SplitBillItemAssignment
    amounts, people = defaultdict(list), defaultdict(list)
    for batch in batches(s.id for s in sessions):
        for sid, pid, value in db.query(a.session_id, a.participant_id, a.amount).filter(
                a.session_id.in_(batch)).order_by(a.id):
            amounts[sid].append((pid, float(value or 0)))
        for person in db.query(p.session_id, p.id, p.user_id, p.role, p.payment_status).filter(
                p.session_id.in_(batch), p.status == 'joined').order_by(p.created_at, p.id):
            people[person.session_id].append(person)
    totals, _ = prices(db, [s.case_id for s in sessions])
    result = []
    for s in sessions:
        joined = people[s.id]
        me = next((person for person in joined if person.user_id == uid), None)
        if not me:
            continue
        total = totals.get(s.case_id, 0)
        assigned = round(sum(value for _, value in amounts[s.id]), 2)
        subtotal = round(sum(value for pid, value in amounts[s.id] if pid == me.id), 2)
        tip = bills.participant_tip(s, subtotal, len(joined), me.role)
        result.append(dict(session_id=s.id, case_id=s.case_id, token=s.token,
                           source_name=labels[s.case_id], created_at=s.created_at,
                           status='settled' if s.status in ('closed', 'settled') else s.status,
                           role='owner' if s.owner_user_id == uid else 'participant',
                           currency=s.currency, bill_total=total, remaining_total=round(max(0, total-assigned), 2),
                           my_total=round(subtotal+tip, 2), payment_status=me.payment_status or 'unpaid',
                           joined_participants_count=len(joined), expected_participants_count=s.expected_participants_count))
    return result


def merchants(db, query, uid, search, offset, key, size, pending=False):
    session = bills.SplitBillSession
    # Only lightweight keys cross the full dataset. Page boundaries never split a merchant.
    index_query = query.with_entities(session.id.label('id'), session.case_id.label('case_id'),
                                     session.currency.label('currency'), session.created_at.label('created_at'))
    if pending:
        # A hidden or settled split still counts as a split. Only owned scans
        # with actual items can enter the queue without a session.
        case, item, visibility = bills.Case, bills.ReceiptItem, HistoryVisibility
        unsplit = (db.query(null().label('id'), case.id.label('case_id'),
                            func.min(item.currency).label('currency'), case.created_at.label('created_at'))
                   .select_from(case).join(item, item.case_id == case.id)
                   .outerjoin(visibility, and_(visibility.user_id == uid, visibility.kind == 'receipt',
                                               visibility.source_id == case.id))
                   .filter(case.user_id == uid, func.coalesce(visibility.state, 'active') == 'active',
                           ~db.query(session.id).filter(session.case_id == case.id).exists())
                   .group_by(case.id, case.created_at))
        index_query = index_query.union_all(unsplit)
    index_table = index_query.subquery()
    index = db.query(index_table).order_by(index_table.c.created_at.desc().nullslast(),
                    index_table.c.case_id.desc(), index_table.c.id.desc()).all()
    labels = {}
    for batch in batches(row.case_id for row in index):
        labels.update(receipt_labels(db, batch))
    groups = {}
    for row in index:
        name = ' '.join(labels[row.case_id].split())
        normalized = name.casefold()
        if search and search not in normalized:
            continue
        group = sha256(normalized.encode()).hexdigest()
        if not key or group == key:
            groups.setdefault(group, []).append(row)
    if key:
        records = groups.get(key, [])
        window = records[offset:offset+size]
        ids = [r.id for r in window if r.id is not None]
        page = query.add_columns(bills.Case.user_id).filter(session.id.in_(ids)).order_by(session.created_at.desc().nullslast(), session.id.desc()).all()
        notes = {s.id: (note or '', owner == uid) for s, note, owner in page}
        result = rows(db, [s for s, _, _ in page], uid, labels)
        by_id = {r['session_id']: dict(r, history_note=notes[r['session_id']][0],
                                      source_owned=notes[r['session_id']][1]) for r in result}
        amounts, _ = prices(db, [r.case_id for r in window if r.id is None])
        entries = []
        for r in window:
            if r.id is None:
                entries.append(dict(case_id=r.case_id, created_at=r.created_at, status='unsplit',
                                    currency=r.currency, bill_total=amounts[r.case_id], source_owned=True))
            elif r.id in by_id:
                entries.append(by_id[r.id])
        return dict(bills=entries, count=len(records), page_size=size)
    selected = list(groups.items())[offset:offset+size]
    values, _ = prices(db, [r.case_id for _, records in selected for r in records])
    result = []
    for group, records in selected:
        totals = defaultdict(Decimal)
        for r in records:
            totals[r.currency or '—'] += Decimal(str(values.get(r.case_id, 0)))
        result.append(dict(key=group, name=labels[records[0].case_id], latest=records[0].created_at,
                           count=len(records), totals={k: str(v) for k,v in sorted(totals.items())}))
    return dict(groups=result, count=len(groups), page_size=size)
