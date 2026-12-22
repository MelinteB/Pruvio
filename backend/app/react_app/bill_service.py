"""Generated from installed Pruvs business service. React transition events are atomic."""
import os
import re
import secrets
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.models.case import Case
from app.services.receipt_currency_service import normalize_currency
from app.models.user import User
from app.models.receipt_item import ReceiptItem
from app.models.split_bill_session import SplitBillSession
from app.models.split_bill_participant import SplitBillParticipant
from app.models.split_bill_item_assignment import SplitBillItemAssignment
from app.services.receipt_translation_service import translate_receipt_item_names


from app.react_app.bill_cents import balanced_amounts, minor

MONEY_TOLERANCE = 0.0
QUANTITY_TOLERANCE = 1e-6


def get_owner_participant(db: Session, session: SplitBillSession) -> SplitBillParticipant | None:
    return (
        db.query(SplitBillParticipant)
        .filter(
            SplitBillParticipant.session_id == session.id,
            SplitBillParticipant.role == "owner",
        )
        .first()
    )


def get_participant_by_session_and_phone(
    db: Session,
    session: SplitBillSession,
    phone_number: str,
) -> SplitBillParticipant | None:
    normalized_phone = normalize_phone_number(phone_number)
    return (
        db.query(SplitBillParticipant)
        .filter(
            SplitBillParticipant.session_id == session.id,
            SplitBillParticipant.phone_number == normalized_phone,
        )
        .first()
    )


def get_public_base_url() -> str:
    return os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def normalize_phone_number(phone_number: str) -> str:
    raw = (phone_number or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        raise ValueError("Phone number is required.")
    if raw.startswith("+"):
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        return "+40" + digits[1:]
    return "+" + digits


def generate_session_token() -> str:
    return "sb_" + secrets.token_urlsafe(16)


def generate_participant_token() -> str:
    return "pt_" + secrets.token_urlsafe(16)


def build_share_url(token: str) -> str:
    return f"{get_public_base_url()}/s/{token}"


def build_qr_url(token: str) -> str:
    return f"{get_public_base_url()}/split-bill/sessions/{token}/qr"


def build_widget_url(token: str, participant_id: int | None = None) -> str:
    base = f"{get_public_base_url()}/split-bill/sessions/{token}/widget-ui"
    if participant_id:
        return f"{base}?participant_id={participant_id}"
    return base


def build_participant_url(session_token: str, participant_token: str) -> str:
    return (
        f"{get_public_base_url()}/split-bill/sessions/"
        f"{session_token}/p/{participant_token}/widget-ui"
    )


def get_user_by_phone_number(db: Session, phone_number: str) -> User | None:
    normalized_phone = normalize_phone_number(phone_number)
    return db.query(User).filter(User.phone_number == normalized_phone).first()


def create_pending_user_if_missing(
    db: Session,
    phone_number: str,
    display_name: str | None = None,
) -> User:
    normalized_phone = normalize_phone_number(phone_number)
    existing_user = db.query(User).filter(User.phone_number == normalized_phone).first()
    if existing_user:
        return existing_user

    user = User(
        phone_number=normalized_phone,
        name=display_name,
        status="pending_join",
        accepted_terms=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_joined_participants(db: Session, session: SplitBillSession) -> list[SplitBillParticipant]:
    return (
        db.query(SplitBillParticipant)
        .filter(SplitBillParticipant.session_id == session.id,
                SplitBillParticipant.status == "joined")
        .order_by(SplitBillParticipant.created_at.asc())
        .all()
    )


def get_joined_participants_count(db: Session, session: SplitBillSession) -> int:
    return (
        db.query(SplitBillParticipant)
        .filter(SplitBillParticipant.session_id == session.id,
                SplitBillParticipant.status == "joined")
        .count()
    )


def ensure_owner_participant(
    db: Session,
    session: SplitBillSession,
    owner: User,
) -> SplitBillParticipant:
    existing = (
        db.query(SplitBillParticipant)
        .filter(
            SplitBillParticipant.session_id == session.id,
            SplitBillParticipant.user_id == owner.id,
        )
        .first()
    )
    if existing:
        existing.role = "owner"
        existing.status = "joined"
        db.commit()
        db.refresh(existing)
        return existing

    participant = SplitBillParticipant(
        session_id=session.id,
        user_id=owner.id,
        display_name=owner.name or "Owner",
        phone_number=owner.phone_number,
        participant_token=generate_participant_token(),
        role="owner",
        status="joined",
    )
    db.add(participant)
    db.commit()
    db.refresh(participant)
    return participant


def create_split_bill_session(
    db: Session,
    case_id: int,
    owner_user_id: int,
    expected_participants_count: int,
) -> SplitBillSession:
    if expected_participants_count < 1:
        raise ValueError("Expected participants count must be at least 1.")
    if expected_participants_count > 20:
        raise ValueError("Expected participants count cannot be greater than 20.")

    owner = db.query(User).filter(User.id == owner_user_id).first()
    if not owner:
        raise ValueError("Owner user not found.")
    if owner.status != "active":
        raise ValueError("Owner user must be active before creating a split bill session.")

    case = db.query(Case).filter(Case.id == case_id).with_for_update().first()
    if not case or case.user_id != owner_user_id:
        raise ValueError("Only the receipt owner can start this split bill.")

    items = db.query(ReceiptItem).filter(ReceiptItem.case_id == case_id).all()
    if not items:
        raise ValueError("No receipt items found for this case.")

    currencies = {normalize_currency(item.currency) for item in items}
    if None in currencies or len(currencies) != 1:
        raise ValueError("Choose and save the receipt currency on the receipt review page first.")

    existing = (
        db.query(SplitBillSession)
        .filter(
            SplitBillSession.case_id == case_id,
            SplitBillSession.status == "open",
        )
        .order_by(SplitBillSession.created_at.desc())
        .first()
    )
    if existing:
        ensure_owner_participant(db, existing, owner)
        # Idempotent open: a retry or competing tab must never silently change
        # people, allocations or payment state. Use the explicit update endpoint.
        return existing

    currency = items[0].currency or "—"
    session = SplitBillSession(
        case_id=case_id,
        owner_user_id=owner_user_id,
        token=generate_session_token(),
        status="open",
        currency=currency,
        expected_participants_count=expected_participants_count,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    ensure_owner_participant(db, session, owner)
    return session


def get_split_bill_session_by_token(db: Session, token: str) -> SplitBillSession | None:
    return db.query(SplitBillSession).filter(SplitBillSession.token == token).first()


def get_split_bill_participant_by_id(db: Session, participant_id: int) -> SplitBillParticipant | None:
    return db.query(SplitBillParticipant).filter(SplitBillParticipant.id == participant_id).first()


def get_split_bill_participant_by_token(
    db: Session,
    participant_token: str,
) -> SplitBillParticipant | None:
    return (
        db.query(SplitBillParticipant)
        .filter(SplitBillParticipant.participant_token == participant_token)
        .first()
    )


def get_participant_by_session_and_user(
    db: Session,
    session: SplitBillSession,
    user: User,
) -> SplitBillParticipant | None:
    return (
        db.query(SplitBillParticipant)
        .filter(
            SplitBillParticipant.session_id == session.id,
            SplitBillParticipant.user_id == user.id,
        )
        .first()
    )


def create_split_bill_participant(
    db: Session,
    session: SplitBillSession,
    display_name: str,
) -> SplitBillParticipant:
    name = (display_name or "").strip()
    if not name:
        raise ValueError("Display name is required.")

    participant = SplitBillParticipant(
        session_id=session.id,
        user_id=None,
        display_name=name,
        phone_number=None,
        participant_token=generate_participant_token(),
        role="participant",
        status="joined",
    )
    db.add(participant)
    db.commit()
    db.refresh(participant)
    return participant


def join_split_bill_session(
    db: Session,
    session: SplitBillSession,
    phone_number: str | None = None,
    display_name: str | None = None,
) -> dict:
    if session.status != "open":
        return {
            "status": "session_closed",
            "message": "This split bill session is no longer open.",
            "user_status": None,
            "participant_id": None,
            "participant_token": None,
            "display_name": None,
            "widget_url": None,
        }

    joined_count = get_joined_participants_count(db, session)

    # Standalone app path: joining only requires a display name.
    if not phone_number:
        name = (display_name or "").strip()
        if not name:
            raise ValueError("Please enter your name.")
        if joined_count >= session.expected_participants_count:
            return {
                "status": "session_full",
                "message": "All expected participants have already joined this bill.",
                "user_status": None,
                "participant_id": None,
                "participant_token": None,
                "display_name": name,
                "widget_url": None,
            }

        participant = create_split_bill_participant(db, session, name)
        return {
            "status": "joined",
            "message": "You joined the split bill session.",
            "user_status": None,
            "participant_id": participant.id,
            "participant_token": participant.participant_token,
            "display_name": participant.display_name,
            "widget_url": build_participant_url(session.token, participant.participant_token),
        }

    # Backward-compatible phone/account path.
    normalized_phone = normalize_phone_number(phone_number)
    user = db.query(User).filter(User.phone_number == normalized_phone).first()
    if not user:
        user = create_pending_user_if_missing(db, normalized_phone, display_name)
        return {
            "status": "requires_onboarding",
            "message": "This phone number is not active in Pruvs yet.",
            "user_status": user.status,
            "participant_id": None,
            "participant_token": None,
            "display_name": display_name,
            "widget_url": None,
        }
    if session.owner_user_id == user.id:
        raise ValueError("You are the owner of this bill and cannot join through the shared link. Sign out or use another account.")
    if user.status != "active":
        return {
            "status": "requires_onboarding",
            "message": "Your Pruvs account is not active yet.",
            "user_status": user.status,
            "participant_id": None,
            "participant_token": None,
            "display_name": user.name or display_name,
            "widget_url": None,
        }

    existing = get_participant_by_session_and_user(db, session, user)
    if not existing:
        existing = get_participant_by_session_and_phone(db, session, normalized_phone)
    if existing:
        if existing.status in ("removed", "revoked", "blocked"):
            raise ValueError("You no longer have access to this bill invitation.")
        existing.user_id = existing.user_id or user.id
        existing.phone_number = existing.phone_number or normalized_phone
        if display_name:
            existing.display_name = display_name
        existing.status = "joined"
        db.commit()
        db.refresh(existing)
        return {
            "status": "already_joined",
            "message": "You already joined this split bill session.",
            "user_status": user.status,
            "participant_id": existing.id,
            "participant_token": existing.participant_token,
            "display_name": existing.display_name,
            "widget_url": build_participant_url(session.token, existing.participant_token),
        }

    if joined_count >= session.expected_participants_count:
        return {
            "status": "session_full",
            "message": "All expected participants have already joined this bill.",
            "user_status": user.status,
            "participant_id": None,
            "participant_token": None,
            "display_name": user.name or display_name,
            "widget_url": None,
        }

    participant = SplitBillParticipant(
        session_id=session.id,
        user_id=user.id,
        display_name=display_name or user.name or normalized_phone,
        phone_number=normalized_phone,
        participant_token=generate_participant_token(),
        role="participant",
        status="joined",
    )
    db.add(participant)
    db.commit()
    db.refresh(participant)
    return {
        "status": "joined",
        "message": "You joined the split bill session.",
        "user_status": user.status,
        "participant_id": participant.id,
        "participant_token": participant.participant_token,
        "display_name": participant.display_name,
        "widget_url": build_participant_url(session.token, participant.participant_token),
    }


def join_split_bill_session_as_user(db: Session, session: SplitBillSession, user: User) -> dict:
    if not session or not user:
        raise ValueError("Sign in to join this bill.")
    if session.owner_user_id == user.id:
        raise ValueError("You are the owner of this bill and cannot join through the shared link. Sign out or use another account.")
    if session.status != "open":
        raise ValueError("This split bill session is no longer open.")
    if user.status != "active":
        raise ValueError("Your Pruvs account must be active before joining a bill.")

    existing = get_participant_by_session_and_user(db, session, user)
    if existing:
        # An explicit removal/revocation is not undone by replaying an old
        # invitation link. The owner must create a new authorized flow.
        if existing.status in ('removed', 'revoked', 'blocked'):
            raise HTTPException(403, 'You no longer have access to this bill invitation.')
        existing.display_name = user.name or existing.display_name or user.email or user.phone_number
        existing.phone_number = user.phone_number
        existing.status = "joined"
        db.commit()
        db.refresh(existing)
        return {
            "status": "already_joined",
            "participant_id": existing.id,
            "participant_token": existing.participant_token,
            "widget_url": build_widget_url(session.token, existing.id) if existing.role == "owner" else build_participant_url(session.token, existing.participant_token),
        }

    if get_joined_participants_count(db, session) >= session.expected_participants_count:
        raise ValueError("All expected participants have already joined this bill.")

    participant = SplitBillParticipant(
        session_id=session.id,
        user_id=user.id,
        display_name=user.name or user.email or user.phone_number,
        phone_number=user.phone_number,
        participant_token=generate_participant_token(),
        role="participant",
        status="joined",
    )
    db.add(participant)
    db.flush()
    from app.react_app.events import enqueue_participant_joined
    enqueue_participant_joined(db, session, participant)
    from app.react_app.bill_projects_v7141 import invite_joined_split_participant
    invite_joined_split_participant(db, session, user.id)
    db.commit()
    db.refresh(participant)
    return {
        "status": "joined",
        "participant_id": participant.id,
        "participant_token": participant.participant_token,
        "widget_url": build_participant_url(session.token, participant.participant_token),
    }


def get_session_items(db: Session, session: SplitBillSession) -> list[ReceiptItem]:
    return (
        db.query(ReceiptItem)
        .filter(ReceiptItem.case_id == session.case_id)
        .order_by(ReceiptItem.id.asc())
        .all()
    )


def get_session_assignments(
    db: Session,
    session: SplitBillSession,
) -> list[SplitBillItemAssignment]:
    return (
        db.query(SplitBillItemAssignment)
        .filter(SplitBillItemAssignment.session_id == session.id)
        .order_by(SplitBillItemAssignment.id.asc())
        .all()
    )


def _ensure_item_translations(db: Session, items: list[ReceiptItem]) -> None:
    if not items or all(item.source_language for item in items):
        return
    result = translate_receipt_item_names([item.name for item in items])
    if result.error or not result.source_language:
        if result.error:
            print(f"Receipt translation backfill skipped: {result.error}")
        return
    for item in items:
        if not item.source_language:
            item.source_language = result.source_language
        translated = result.translated_names.get(item.name)
        if translated:
            item.translated_name = translated
    db.commit()


def _item_quantity(item: ReceiptItem) -> float:
    quantity = float(item.quantity or 1)
    return quantity if quantity > 0 else 1.0


def _item_unit_price(item: ReceiptItem) -> float:
    if item.unit_price is not None:
        return float(item.unit_price)
    return float(item.total_price or 0) / _item_quantity(item)


def _assignment_quantity(assignment: SplitBillItemAssignment, item: ReceiptItem) -> float:
    if assignment.quantity is not None and float(assignment.quantity) > 0:
        return float(assignment.quantity)
    unit_price = _item_unit_price(item)
    if unit_price > 0:
        return max(0.0, float(assignment.amount or 0) / unit_price)
    return _item_quantity(item)


def _amount_for_quantity(item: ReceiptItem, quantity: float) -> float:
    total_quantity = _item_quantity(item)
    if abs(quantity - total_quantity) <= QUANTITY_TOLERANCE:
        return round(float(item.total_price or 0), 2)
    return round(_item_unit_price(item) * quantity, 2)


def get_close_state(
    db: Session,
    session: SplitBillSession,
    remaining_total: float | None = None,
) -> dict:
    joined_count = get_joined_participants_count(db, session)
    missing_count = max(session.expected_participants_count - joined_count, 0)

    if remaining_total is None:
        remaining_total = get_split_bill_session_summary(db, session)["remaining_total"]

    if session.status != "open":
        reason = "Session is not open."
    elif missing_count > 0:
        reason = f"Waiting for {missing_count} more participant{'s' if missing_count != 1 else ''} to join."
    elif remaining_total > MONEY_TOLERANCE:
        reason = f"Some items are still not assigned. Remaining total: {remaining_total:.2f} {session.currency}."
    else:
        reason = None

    return {
        "can_close": reason is None,
        "close_block_reason": reason,
        "joined_participants_count": joined_count,
        "missing_participants_count": missing_count,
    }


def _tip_settings(session: SplitBillSession) -> tuple[str, float]:
    mode = (session.tip_mode or "none").lower()
    if mode not in {"none", "percent", "fixed"}:
        mode = "none"
    return mode, max(0.0, float(session.tip_value or 0))


def participant_tip(session, item_total, count, role):
    tip_mode, tip_value = _tip_settings(session)
    people = max(count, 1)
    fixed_tip_total = round(tip_value, 2) if tip_mode == "fixed" else 0.0
    base_fixed_share = round(fixed_tip_total / people, 2) if fixed_tip_total else 0.0
    fixed_residue = round(fixed_tip_total - base_fixed_share * people, 2)

    if tip_mode == "percent":
        tip_share = round(item_total * tip_value / 100.0, 2)
    elif tip_mode == "fixed":
        tip_share = base_fixed_share + (fixed_residue if role == "owner" else 0.0)
        tip_share = round(tip_share, 2)
    else:
        tip_share = 0.0

    return tip_share


def _persist_balanced_amounts(db, session, items):
    db.flush()
    assignments = get_session_assignments(db, session)
    amounts = balanced_amounts(items, assignments, open_bill=session.status == "open")
    for a in assignments:
        if amounts[a.id] != minor(a.amount):
            a.amount = amounts[a.id] / 100


def get_split_bill_session_summary(db: Session, session: SplitBillSession, *, ensure_translations: bool = True) -> dict:
    items = get_session_items(db, session)
    if ensure_translations:
        _ensure_item_translations(db, items)
    assignments = get_session_assignments(db, session)
    participants = get_joined_participants(db, session)

    participant_by_id = {participant.id: participant for participant in participants}
    item_by_id = {item.id: item for item in items}
    assignments_by_item: dict[int, list[SplitBillItemAssignment]] = defaultdict(list)
    assignments_by_participant: dict[int, list[SplitBillItemAssignment]] = defaultdict(list)
    for assignment in assignments:
        assignments_by_item[assignment.receipt_item_id].append(assignment)
        assignments_by_participant[assignment.participant_id].append(assignment)

    amounts = balanced_amounts(items, assignments, open_bill=session.status == "open")
    bill_cents = sum(minor(item.total_price) for item in items)
    assigned_cents = sum(amounts.values())
    bill_total = bill_cents / 100
    assigned_total = assigned_cents / 100
    remaining_total = max(0, bill_cents - assigned_cents) / 100

    item_rows = []
    for index, item in enumerate(items, start=1):
        item_assignments = assignments_by_item.get(item.id, [])
        total_quantity = _item_quantity(item)
        assignment_rows = []
        assigned_quantity = 0.0
        for assignment in item_assignments:
            participant = participant_by_id.get(assignment.participant_id)
            quantity = _assignment_quantity(assignment, item)
            assigned_quantity += quantity
            assignment_rows.append({
                "assignment_id": assignment.id,
                "participant_id": assignment.participant_id,
                "assigned_to": participant.display_name if participant else "Participant",
                "quantity": round(quantity, 3),
                "amount": amounts[assignment.id] / 100,
            })
        assigned_quantity = min(total_quantity, assigned_quantity)
        remaining_quantity = max(0.0, total_quantity - assigned_quantity)
        status = (
            "available"
            if assigned_quantity <= QUANTITY_TOLERANCE
            else ("assigned" if remaining_quantity <= QUANTITY_TOLERANCE else "partial")
        )
        sole_assignment = assignment_rows[0] if len(assignment_rows) == 1 else None
        item_rows.append({
            "position": index,
            "item_id": item.id,
            "name": item.name,
            "original_name": item.name,
            "translated_name": item.translated_name,
            "source_language": item.source_language,
            "quantity": total_quantity,
            "unit_price": _item_unit_price(item),
            "total_price": float(item.total_price or 0),
            "currency": item.currency or session.currency,
            "status": status,
            "assigned_quantity": round(assigned_quantity, 3),
            "remaining_quantity": round(remaining_quantity, 3),
            "remaining_amount": _amount_for_quantity(item, remaining_quantity) if remaining_quantity > QUANTITY_TOLERANCE else 0.0,
            "assignments": assignment_rows,
            "assigned_to": sole_assignment["assigned_to"] if sole_assignment else None,
            "participant_id": sole_assignment["participant_id"] if sole_assignment else None,
        })

    tip_mode, tip_value = _tip_settings(session)
    people_count = len(participants)
    # v7.1.19: load linked users and owner in one query, not N per participant.
    referenced_user_ids = {p.user_id for p in participants if p.user_id is not None}
    if session.owner_user_id is not None:
        referenced_user_ids.add(session.owner_user_id)
    linked_users = ({u.id: u for u in db.query(User).filter(User.id.in_(referenced_user_ids)).all()}
                    if referenced_user_ids else {})

    participant_rows = []
    for participant in participants:
        participant_assignments = assignments_by_participant.get(participant.id, [])
        item_total = sum(amounts[a.id] for a in participant_assignments) / 100
        units_count = 0.0
        for assignment in participant_assignments:
            item = item_by_id.get(assignment.receipt_item_id)
            if item:
                units_count += _assignment_quantity(assignment, item)

        # Percentage tips are calculated from each person's own split amount.
        # This keeps the owner and every participant on the same rule and avoids
        # allocating a receipt-wide percentage equally between people with very
        # different shares.
        tip_share = participant_tip(session, item_total, people_count, participant.role)

        linked_user = linked_users.get(participant.user_id)
        participant_rows.append({
            "participant_id": participant.id,
            "user_id": participant.user_id,
            "display_name": participant.display_name,
            "phone_number": linked_user.phone_number if linked_user else participant.phone_number,
            "role": participant.role,
            "status": participant.status,
            "items_count": len(participant_assignments),
            "selection_confirmed_at": (participant.selection_confirmed_at.isoformat() + "Z")
                if participant.selection_confirmed_at and participant_assignments else None,
            "selection_status": (
                "confirmed" if participant.selection_confirmed_at and participant_assignments
                else "selecting" if participant_assignments else "not_started"
            ),
            "units_count": round(units_count, 3),
            "item_total": item_total,
            "tip_share": tip_share,
            "total": round(item_total + tip_share, 2),
            "currency": session.currency,
            "reminder_message": participant.reminder_message,
            "reminder_at": participant.reminder_at.isoformat() if participant.reminder_at else None,
            "payment_status": participant.payment_status or "unpaid",
            "payment_method": participant.payment_method,
            "paid_at": participant.paid_at.isoformat() if participant.paid_at else None,
            "received_at": participant.received_at.isoformat() + "Z" if participant.received_at else None,
            "confirmed_by_user_id": participant.confirmed_by_user_id,
        })

    tip_total = round(sum(float(row["tip_share"] or 0) for row in participant_rows), 2)
    close_state = get_close_state(db, session, remaining_total=remaining_total)
    owner = linked_users.get(session.owner_user_id)
    session_language = owner.preferred_language if owner and owner.preferred_language else "en"
    owner_payment_details = None
    if owner and session.status in {"settled", "closed"}:
        import json
        owner_payment_details = json.loads(session.payment_details_json) if session.payment_details_json else {
            "recipient_name": owner.payment_recipient_name,
            "iban": owner.payment_iban,
            "bank_name": owner.payment_bank_name,
            "bic": owner.payment_bic,
            "revolut_payment_link": owner.revolut_payment_link,
            "payment_note": owner.payment_note,
        }
    return {
        "session_id": session.id,
        "case_id": session.case_id,
        "owner_user_id": session.owner_user_id,
        "token": session.token,
        "status": session.status,
        "expected_participants_count": session.expected_participants_count,
        "joined_participants_count": close_state["joined_participants_count"],
        "missing_participants_count": close_state["missing_participants_count"],
        "bill_total": bill_total,
        "assigned_total": assigned_total,
        "remaining_total": remaining_total,
        "tip_mode": tip_mode,
        "tip_value": tip_value,
        "tip_total": tip_total,
        "grand_total": round(bill_total + tip_total, 2),
        "currency": session.currency,
        "can_close": close_state["can_close"],
        "close_block_reason": close_state["close_block_reason"],
        "participants": participant_rows,
        "items": item_rows,
        "share_url": build_share_url(session.token),
        "qr_url": build_qr_url(session.token),
        "language": session_language,
        "settled_at": session.settled_at.isoformat() if session.settled_at else None,
        "owner_payment_details": owner_payment_details,
    }

def save_participant_selection(
    db: Session,
    session: SplitBillSession,
    participant_id: int,
    selected_quantities: dict[int, float] | None = None,
    selected_item_ids: list[int] | None = None,
) -> dict:
    if session.status != "open":
        raise ValueError("This split bill session is closed.")

    # Serialize assignment changes per split session. This prevents two live
    # participants from claiming the same last unit at nearly the same moment
    # on databases that support SELECT ... FOR UPDATE (for example PostgreSQL).
    locked_session = (
        db.query(SplitBillSession)
        .filter(SplitBillSession.id == session.id)
        .with_for_update()
        .first()
    )
    if not locked_session or locked_session.status != "open":
        raise ValueError("This split bill session is closed.")
    session = locked_session

    participant = get_split_bill_participant_by_id(db, participant_id)
    if not participant or participant.session_id != session.id or participant.status != "joined":
        raise ValueError("Participant does not belong to this split bill session.")

    valid_items = get_session_items(db, session)
    item_by_id = {item.id: item for item in valid_items}

    requested: dict[int, float] = {}
    for raw_id, raw_quantity in (selected_quantities or {}).items():
        item_id = int(raw_id)
        quantity = float(raw_quantity or 0)
        if quantity > QUANTITY_TOLERANCE:
            requested[item_id] = quantity

    legacy_ids = {int(item_id) for item_id in (selected_item_ids or [])}
    invalid_ids = (set(requested) | legacy_ids) - set(item_by_id)
    if invalid_ids:
        raise ValueError(f"Invalid item IDs for this session: {sorted(invalid_ids)}")

    from app.models.split_bill_v7140 import SplitAllocationState, SplitSharedItem
    state=db.get(SplitAllocationState,session.id)
    if state and state.mode=='equal':
        raise ValueError('Switch back to item selection before editing quantities.')
    shared_ids={row.receipt_item_id for row in db.query(SplitSharedItem).filter_by(session_id=session.id).all()}
    # Shared-line allocations are managed only by the owner. Preserve their
    # exact stored fractional quantities when a participant edits another line.
    requested={item_id:qty for item_id,qty in requested.items() if item_id not in shared_ids}
    legacy_ids-=shared_ids
    existing_assignments = get_session_assignments(db, session)
    other_quantity_by_item: dict[int, float] = defaultdict(float)
    for assignment in existing_assignments:
        if assignment.participant_id == participant_id:
            continue
        item = item_by_id.get(assignment.receipt_item_id)
        if item:
            other_quantity_by_item[item.id] += _assignment_quantity(assignment, item)

    # Old API compatibility: an item id means take everything still available
    # to this participant, not the original full line quantity. This is crucial
    # when another participant already claimed only part of a multi-quantity line.
    for item_id in legacy_ids:
        if item_id not in requested:
            requested[item_id] = max(
                0.0,
                _item_quantity(item_by_id[item_id]) - other_quantity_by_item[item_id],
            )

    for item_id, quantity in requested.items():
        item = item_by_id[item_id]
        if quantity < 0:
            raise ValueError("Selected quantity cannot be negative.")
        available = max(0.0, _item_quantity(item) - other_quantity_by_item[item_id])
        if quantity - available > QUANTITY_TOLERANCE:
            raise ValueError(
                f"Only {available:g} unit(s) of '{item.name}' remain available."
            )

    db.query(SplitBillItemAssignment).filter(
        SplitBillItemAssignment.session_id == session.id,
        SplitBillItemAssignment.participant_id == participant_id,
        ~SplitBillItemAssignment.receipt_item_id.in_(shared_ids),
    ).delete(synchronize_session=False)

    for item_id, quantity in requested.items():
        if quantity <= QUANTITY_TOLERANCE:
            continue
        item = item_by_id[item_id]
        db.add(
            SplitBillItemAssignment(
                session_id=session.id,
                participant_id=participant_id,
                receipt_item_id=item.id,
                quantity=round(quantity, 3),
                amount=_amount_for_quantity(item, quantity),
            )
        )

    _persist_balanced_amounts(db, session, valid_items)

    # A changed allocation requires the participant to explicitly confirm again.
    participant.selection_confirmed_at = None
    # Bump the session revision in the SAME transaction as assignment changes;
    # the earlier API implementation committed first, permitting a stale write.
    if state is None:
        state=SplitAllocationState(session_id=session.id,mode='items',revision=0)
        db.add(state)
    state.revision+=1
    state.modified_at=datetime.utcnow()
    db.commit()
    return get_split_bill_session_summary(db, session)

def confirm_participant_selection(
    db: Session, session: SplitBillSession, participant_id: int, actor_user_id: int
) -> dict:
    """Confirm selected items, not payment. Caller holds the bill's session lock."""
    if session.status != "open":
        raise ValueError("This bill is already settled; selections cannot change.")
    participant = db.query(SplitBillParticipant).filter_by(
        id=participant_id, session_id=session.id, user_id=actor_user_id,
        status="joined"
    ).with_for_update().first()
    if not participant:
        raise PermissionError("Only the signed-in participant can confirm their selection.")
    selection_count = db.query(SplitBillItemAssignment.id).filter_by(
        session_id=session.id, participant_id=participant_id
    ).first()
    if not selection_count:
        raise ValueError("Select at least one item before confirming your choice.")
    if participant.selection_confirmed_at is None:
        participant.selection_confirmed_at = datetime.utcnow()
        if participant.role != "owner":
            from app.react_app.events import enqueue_selection_confirmed
            enqueue_selection_confirmed(db, session, participant)
        db.commit()
    return get_split_bill_session_summary(db, session, ensure_translations=False)


def close_split_bill_session(
    db: Session,
    session: SplitBillSession,
    owner_user_id: int,
) -> dict:
    if session.owner_user_id != owner_user_id:
        raise ValueError("Only the bill owner can close this session.")

    summary = get_split_bill_session_summary(db, session)
    if not summary["can_close"]:
        raise ValueError(summary["close_block_reason"])

    _persist_balanced_amounts(db, session, get_session_items(db, session))
    session.status = "settled"
    session.settled_at = datetime.utcnow()
    session.closed_at = session.settled_at
    from app.react_app.events import enqueue_transition
    enqueue_transition(db, session, owner_user_id, 'split_settled')
    db.commit()
    db.refresh(session)
    return {
        "session_id": session.id,
        "status": session.status,
        "closed_at": session.closed_at,
        "message": "Split bill was settled successfully.",
    }



def reopen_split_bill_session(
    db: Session,
    session: SplitBillSession,
    owner_user_id: int,
) -> dict:
    if session.owner_user_id != owner_user_id:
        raise ValueError("Only the bill owner can reopen this session.")
    if session.status == "open":
        raise ValueError("This split bill is already open.")
    if session.status not in {"settled", "closed"}:
        raise ValueError("Only a settled split bill can be reopened.")

    session.status = "open"
    session.settled_at = None
    session.closed_at = None
    session.expires_at = datetime.utcnow() + timedelta(days=7)

    # A reopened split can change amounts, so previous payment state can no
    # longer be treated as current. Reset it for all participants.
    for participant in get_joined_participants(db, session):
        if participant.payment_status in {"paid", "received"}:
            from app.react_app.payment_confirmation import record_event
            record_event(db, session, participant, owner_user_id, "reopened_reset")
        participant.payment_status = "unpaid"
        participant.payment_method = None
        participant.paid_at = None
        participant.received_at = None
        participant.confirmed_by_user_id = None
        participant.selection_confirmed_at = None

    from app.react_app.events import enqueue_transition
    enqueue_transition(db, session, owner_user_id, 'split_reopened')
    db.commit()
    db.refresh(session)
    return get_split_bill_session_summary(db, session)


def list_split_bill_sessions_for_user(
    db: Session,
    user_id: int,
    limit: int = 100,
) -> list[dict]:
    rows = (
        db.query(SplitBillParticipant, SplitBillSession)
        .join(SplitBillSession, SplitBillSession.id == SplitBillParticipant.session_id)
        .filter(SplitBillParticipant.user_id == user_id, SplitBillParticipant.status == 'joined')
        .order_by(SplitBillSession.created_at.desc())
        .limit(limit)
        .all()
    )

    result: list[dict] = []
    seen_session_ids: set[int] = set()
    for participant, session in rows:
        if session.id in seen_session_ids:
            continue
        seen_session_ids.add(session.id)
        summary = get_split_bill_session_summary(db, session, ensure_translations=False)
        current = next(
            (row for row in summary["participants"] if row["participant_id"] == participant.id),
            None,
        ) or {}
        is_owner = session.owner_user_id == user_id or participant.role == "owner"
        status = "settled" if session.status in {"settled", "closed"} else session.status
        widget_url = (
            build_widget_url(session.token, participant.id)
            if is_owner
            else build_participant_url(session.token, participant.participant_token)
        )
        result.append({
            "session_id": session.id,
            "case_id": session.case_id,
            "token": session.token,
            "status": status,
            "role": "owner" if is_owner else "participant",
            "participant_id": participant.id,
            "participant_token": participant.participant_token,
            "created_at": session.created_at,
            "settled_at": session.settled_at,
            "joined_participants_count": summary["joined_participants_count"],
            "bill_total": summary["bill_total"],
            "assigned_total": summary["assigned_total"],
            "remaining_total": summary["remaining_total"],
            "tip_total": summary["tip_total"],
            "grand_total": summary["grand_total"],
            "my_item_total": float(current.get("item_total") or 0),
            "my_tip": float(current.get("tip_share") or 0),
            "my_total": float(current.get("total") or 0),
            "currency": summary["currency"],
            "widget_url": widget_url,
        })
    return result

def update_session_tip(
    db: Session, session: SplitBillSession, owner_user_id: int, mode: str, value: float
) -> dict:
    if session.status != "open":
        raise ValueError("Tip can only be changed while the split is open.")
    if session.owner_user_id != owner_user_id:
        raise ValueError("Only the bill owner can change the tip.")
    mode = (mode or "none").lower()
    if mode not in {"none", "percent", "fixed"}:
        raise ValueError("Tip mode must be none, percent, or fixed.")
    value = max(0.0, float(value or 0))
    if mode == "percent" and value > 100:
        raise ValueError("Tip percentage cannot be greater than 100%.")
    session.tip_mode = mode
    session.tip_value = 0.0 if mode == "none" else value
    db.commit()
    db.refresh(session)
    return get_split_bill_session_summary(db, session)


def send_participant_reminder(
    db: Session, session: SplitBillSession, owner_user_id: int, participant_id: int, message: str
) -> dict:
    if session.owner_user_id != owner_user_id:
        raise ValueError("Only the bill owner can send reminders.")
    participant = get_split_bill_participant_by_id(db, participant_id)
    if not participant or participant.session_id != session.id:
        raise ValueError("Participant not found.")
    if not participant.user_id or participant.status != "joined":
        raise ValueError("The participant must join Pruvs before an in-app or email reminder can be sent.")
    if participant.reminder_at and datetime.utcnow() - participant.reminder_at < timedelta(seconds=60):
        raise ValueError("Wait one minute before sending another reminder to this participant.")
    if participant.payment_status == "received":
        raise ValueError("Reverse the receipt confirmation before requesting payment again.")
    reconfirm = participant.payment_status == "paid"
    if reconfirm:
        from app.react_app.payment_confirmation import record_event
        record_event(db, session, participant, owner_user_id, "reminder_reset")
        participant.payment_status = "unpaid"
        participant.payment_method = None
        participant.paid_at = None
    participant.reminder_message = (message or "").strip()[:500] or "Please complete your Pruvs split bill."
    participant.reminder_at = datetime.utcnow()
    from app.react_app.events import enqueue_reminder
    enqueue_reminder(db, session, participant, reconfirm=reconfirm)
    db.commit()
    db.refresh(participant)
    return {"participant_id": participant.id, "reminder_at": participant.reminder_at.isoformat()}


def record_participant_payment_status(
    db: Session, session: SplitBillSession, participant_id: int, method: str, paid: bool = False
) -> dict:
    if session.status not in {"settled", "closed"}:
        raise ValueError("Payment options become available after the split is settled.")
    participant = get_split_bill_participant_by_id(db, participant_id)
    if not participant or participant.session_id != session.id:
        raise ValueError("Participant not found.")
    if participant.role == "owner" or not participant.user_id:
        raise ValueError("Only joined participants can report a payment to the owner.")
    method = (method or "").lower()
    if method not in {"revolut", "bank_transfer", "payment_link", "cash"}:
        raise ValueError("Payment method must pay the bill owner directly.")
    if participant.payment_status == "received":
        return get_split_bill_session_summary(db, session)
    if paid and participant.payment_status == "paid":
        # A duplicate click must not silently rewrite the method without an audit event.
        return get_split_bill_session_summary(db, session)
    if not paid and participant.payment_status == "paid":
        # Opening the payment link again must not undo a saved declaration.
        return get_split_bill_session_summary(db, session)
    newly_paid = paid and participant.payment_status != "paid"
    participant.payment_method = method
    participant.payment_status = "paid" if paid else "initiated"
    participant.paid_at = datetime.utcnow() if paid else None
    if newly_paid:
        from app.react_app.payment_confirmation import record_event
        record_event(db, session, participant, participant.user_id, "reported")
        from app.react_app.events import enqueue_payment_marked
        enqueue_payment_marked(db, session, participant)
    db.commit()
    db.refresh(participant)
    return get_split_bill_session_summary(db, session)


def update_expected_participants_count(
    db: Session,
    session: SplitBillSession,
    owner_user_id: int,
    expected_participants_count: int,
) -> dict:
    if session.status != "open":
        raise ValueError("This split bill session is closed.")
    if session.owner_user_id != owner_user_id:
        raise ValueError("Only the bill owner can change the participant count.")

    joined_count = get_joined_participants_count(db, session)
    if expected_participants_count < joined_count:
        raise ValueError(
            f"Participant count cannot be lower than {joined_count}, because those participants have already joined."
        )
    if expected_participants_count > 20:
        raise ValueError("Participant count cannot be greater than 20.")

    session.expected_participants_count = expected_participants_count
    db.commit()
    db.refresh(session)
    return get_split_bill_session_summary(db, session)
