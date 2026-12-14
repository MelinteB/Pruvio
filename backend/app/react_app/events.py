"""Incoming split events; enqueue in the same transaction as the bill transition."""
from app.services.push_service import enqueue, is_romanian
from app.models.user import User
from app.models.split_bill_participant import SplitBillParticipant
from app.react_app.receipt_labels import receipt_label


def enqueue_participant_joined(db, session, participant):
    """Create one localized Inbox/push/email event per joined account."""
    joined = (db.query(SplitBillParticipant)
              .filter_by(session_id=session.id, status='joined')
              .order_by(SplitBillParticipant.id).all())
    name = receipt_label(db, session.case_id)
    actor = (participant.display_name or 'Participant').strip()[:70]
    count = f'{len(joined)}/{session.expected_participants_count}'
    names = ', '.join((person.display_name or 'Participant').strip()[:35] for person in joined)
    if len(names) > 110:
        names = names[:107].rsplit(', ', 1)[0] + '…'
    for person in joined:
        if not person.user_id:
            continue  # Guests without an account cannot receive account notifications.
        user = db.get(User, person.user_id)
        if not user or user.status != 'active':
            continue
        ro = is_romanian(user)
        title = f"{'Participant nou' if ro else 'Participant joined'} · {name}"
        if person.id == participant.id:
            body = (f'{actor}, te-ai alăturat notei {name}. Participanți ({count}): {names}.' if ro else
                    f'{actor}, you joined {name}. Participants ({count}): {names}.')
        else:
            body = (f'{actor} s-a alăturat notei {name}. Participanți ({count}): {names}.' if ro else
                    f'{actor} joined {name}. Participants ({count}): {names}.')
        enqueue(db, user.id, 'participant_joined', title, body, f'/bill/{session.token}')


def enqueue_selection_confirmed(db, session, participant):
    """Send one owner-scoped Inbox notification when a participant clicks Next.

    Called only on first confirmation after each selection edit. No payment claim.
    """
    if not participant.user_id or participant.user_id == session.owner_user_id:
        return
    owner = db.get(User, session.owner_user_id)
    if not owner or owner.status != 'active':
        return
    label = receipt_label(db, session.case_id)
    actor = (participant.display_name or 'Participant').strip()[:90]
    ro = is_romanian(owner)
    title = ('Selecție finalizată' if ro else 'Item selection completed') + ' · ' + label
    body = (
        f'{actor} a confirmat articolele selectate. Verifică sumarul notei și opțiunile disponibile.'
        if ro else
        f'{actor} confirmed their selected items. Review the bill summary and owner controls.'
    )
    enqueue(db, owner.id, 'selection_confirmed', title, body, f'/bill/{session.token}')

def enqueue_transition(db,session,actor_user_id,kind):
    if kind not in ('split_settled','split_reopened') or session.owner_user_id!=actor_user_id:
        raise ValueError('Invalid split transition.')
    from app.react_app.bill_service import get_split_bill_session_summary
    name = receipt_label(db, session.case_id)
    owner = db.get(User, actor_user_id)
    actor = (owner.name or 'The owner') if owner else 'The owner'
    summary = get_split_bill_session_summary(db, session, ensure_translations=False)
    for participant in summary['participants']:
        uid = participant['user_id']
        if not uid or uid == actor_user_id:
            continue
        recipient = db.get(User, uid)
        ro = recipient and is_romanian(recipient)
        share = f"{participant['total']:.2f} {session.currency}"
        if ro:
            title = f"{'Notă închisă' if kind == 'split_settled' else 'Notă redeschisă'} · {name}"
            body = (f'{actor} a închis nota {name}. Cota ta: {share}, inclusiv '
                    f"{participant['tip_share']:.2f} {session.currency} bacșiș. Verifică detaliile plății."
                    if kind == 'split_settled' else
                    f'{actor} a redeschis nota {name}. Cota ta actuală: {share}. '
                    'Plățile declarate au fost resetate; verifică modificările înainte de plată.')
        else:
            title = f"Split {'settled' if kind == 'split_settled' else 'reopened'} · {name}"
            body = (f'{actor} settled {name}. Your share: {share}, including '
                    f"{participant['tip_share']:.2f} {session.currency} tip. Review payment details."
                    if kind == 'split_settled' else
                    f'{actor} reopened {name}. Your current allocation: {share}. '
                    'Payment statuses were reset; review any changes before paying.')
        enqueue(db, uid, kind, title, body, f'/bill/{session.token}')


def enqueue_reminder(db, session, participant, *, reconfirm=False):
    recipient = db.get(User, participant.user_id)
    if not recipient:
        raise ValueError('The participant account is no longer available.')
    from app.react_app.bill_service import get_split_bill_session_summary
    summary = get_split_bill_session_summary(db, session, ensure_translations=False)
    own = next((row for row in summary['participants'] if row['participant_id'] == participant.id), None)
    share = f"{own['total']:.2f} {session.currency}" if own else session.currency
    name = receipt_label(db, session.case_id)
    custom = participant.reminder_message or ''
    defaults = ('Please complete your Pruvs split bill.', 'Please complete your Pruvs bill payment.')
    custom = '' if custom in defaults else custom
    settled = session.status in ('settled','closed')
    if is_romanian(recipient):
        title = f'Memento plată · {name}'
        body = (f'Cota ta pentru {name}: {share}. '
                + ('Verifică selecția. Plata devine disponibilă după închiderea notei.' if not settled else 'Organizatorul îți cere să reconfirmi plata în Pruvs.' if reconfirm else 'Verifică și achită cota ta în Pruvs.'))
    else:
        title = f'Payment reminder · {name}'
        body = (f'Your share for {name}: {share}. '
                + ('Review your selection. Payment becomes available when the owner closes the bill.' if not settled else 'The owner asks you to reconfirm your payment in Pruvs.' if reconfirm else 'Review and pay your share in Pruvs.'))
    if custom:
        body += ' ' + custom
    enqueue(db, recipient.id, 'reminder', title, body, f'/bill/{session.token}')


def enqueue_payment_confirmation(db, session, participant, kind):
    """Enqueue an owner or participant status change in the same DB transaction."""
    from app.services.push_service import enqueue
    name = receipt_label(db, session.case_id)
    amount = f"{getattr(participant, 'display_name', 'Participant')}: payment for {name}"
    owner = db.get(User, session.owner_user_id)
    if kind == 'withdrawn':
        if not owner or owner.status != 'active':
            return
        ro = is_romanian(owner)
        title = f"{'Plată retrasă' if ro else 'Payment report withdrawn'} · {name}"
        body = (f"{participant.display_name} și-a retras confirmarea de plată. Verifică situația." if ro else
                f"{participant.display_name} withdrew their payment report. Please review the bill.")
        enqueue(db, owner.id, 'payment_withdrawn', title, body, f'/bill/{session.token}')
        return
    recipient = db.get(User, participant.user_id) if participant.user_id else None
    if not recipient or recipient.status != 'active':
        return
    ro = is_romanian(recipient)
    if kind == 'received':
        title = f"{'Încasare confirmată' if ro else 'Payment receipt confirmed'} · {name}"
        body = ('Organizatorul a confirmat primirea plății tale. Aceasta este confirmarea organizatorului, nu a băncii.' if ro else
                'The bill owner confirmed receiving your payment. This is an owner acknowledgment, not bank verification.')
    elif kind == 'receipt_reversed':
        title = f"{'Confirmare retrasă' if ro else 'Receipt confirmation reversed'} · {name}"
        body = ('Organizatorul a retras confirmarea încasării. Plata ta rămâne declarată.' if ro else
                'The owner reversed their receipt acknowledgment. Your payment is still reported, not confirmed.')
    else:
        raise ValueError('Unknown notification type')
    enqueue(db, recipient.id, 'payment_received' if kind == 'received' else 'payment_receipt_reversed',
            title, body, f'/bill/{session.token}')


def enqueue_payment_marked(db, session, participant):
    """Tell the owner about a participant's self-reported payment."""
    if not participant.user_id or participant.user_id == session.owner_user_id:
        return
    owner = db.get(User, session.owner_user_id)
    if not owner:
        return
    from app.react_app.bill_service import get_split_bill_session_summary
    summary = get_split_bill_session_summary(db, session, ensure_translations=False)
    share = next((row for row in summary['participants'] if row['participant_id'] == participant.id), None)
    amount = f"{share['total']:.2f} {session.currency}" if share else f"0.00 {session.currency}"
    name = receipt_label(db, session.case_id)
    actor = (participant.display_name or 'A participant').strip()[:120]
    if is_romanian(owner):
        method = {'bank_transfer':'transfer bancar','payment_link':'link de plată','cash':'numerar'}.get(participant.payment_method,'Revolut')
        title = f'Plată declarată · {name}'
        body = f'{actor} a marcat cota sa de {amount} ca plătită prin {method}. Verifică încasarea.'
    else:
        method = {'bank_transfer':'bank transfer','payment_link':'payment link','cash':'cash'}.get(participant.payment_method,'Revolut')
        title = f'Payment reported · {name}'
        body = f'{actor} marked their share of {amount} as paid via {method}. Please verify receipt of the payment.'
    enqueue(db, owner.id, 'payment_marked', title, body, f'/bill/{session.token}')
