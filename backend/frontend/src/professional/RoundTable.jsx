import { t } from '../i18n';
import {participantColors, participantStyle} from '../participant-colors';
import React from 'react';
import { CheckCircle2, Users, UserRoundPlus, ReceiptText, Crown, ClipboardCheck, Wallet, Clock, ArrowRight, LockKeyhole } from 'lucide-react';
import { money } from '../api';
import './table-journey.css';

export function initials(name) {
  const words = String(name || 'Guest').trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words.at(-1)[0] : words[0]?.slice(0, 2) || 'G').toUpperCase();
}

function ParticipantAvatar({ participant, isMe, currency, compact = false, colors = {} }) {
  const paid = participant.payment_status === 'received';
  const className = ['pruvs-table-person', paid && 'is-paid', participant.role === 'owner' && 'is-owner', isMe && 'is-me', compact && 'is-compact'].filter(Boolean).join(' ');
  return <div className={className} style={participantStyle(colors, participant.participant_id)}>
    <div className="pruvs-table-face" aria-hidden="true">{initials(participant.display_name)}{paid && <CheckCircle2 size={14} className="pruvs-table-paid-icon" />}</div>
    <strong>{participant.display_name || t('Guest')}{isMe ? ' (' + t('you') + ')' : ''}</strong>
    {participant.role === 'owner' && <small className="table-owner-label"><Crown size={12}/>{t('Owner')}</small>}
    <small>{participant.role === 'owner' ? t('Bill organizer') : participant.payment_status === 'received' ? t('Owner confirmed receipt') : participant.payment_status === 'paid' ? t('Payment reported') : t('Awaiting payment')}</small>
    <small>{money(participant.total, currency)}</small>
  </div>;
}

export default function RoundTable({ participants = [], myParticipantId, expectedCount = 0, currency = 'RON', status = 'open', onInvite }) {
  const people = participants.filter(Boolean);
  const colors = participantColors(people);
  const extraSeats = Math.max(0, Number(expectedCount || 0) - people.length);
  const useRing = people.length <= 8;
  const ordered = [...people].sort((a,b) => Number(b.role === 'owner') - Number(a.role === 'owner'));
  const seats = [2,8,4,6,1,3,7,9];
  return <section className="pruvs-table-panel" aria-label={t("Participant table view" )}>
    <div className="pruvs-table-heading">
      <div><h3>{t('At the table')}</h3><p>{t("See who's sharing the bill. Updated from the live session.")}</p></div>
      <div className="row wrap"><span className="pruvs-table-count"><Users size={15} /> {people.length} {t('joined')}</span>{typeof onInvite === 'function' && status === 'open' && <button type="button" className="pruvs-invite-table-btn" onClick={onInvite}><UserRoundPlus size={16}/> {t("Invite more")}</button>}</div>
    </div>
    {useRing ? <div className="pruvs-table-scene">
      <div className="pruvs-table-center" aria-hidden="true">
        <ReceiptText size={25} /><strong>{status === 'open' ? t('Sharing') : t('Closed')}</strong><small>{t("Pruvs")}</small>
      </div>
      {ordered.map((p,i) => <div key={p.participant_id} className="pruvs-table-position" style={{'--seat-row':Math.ceil(seats[i]/3), '--seat-col':(seats[i]-1)%3+1, '--arrival-delay': Math.min(i,7)*65+'ms', '--seat-dx': ((seats[i]-1)%3-1)*12+'px', '--seat-dy': (Math.ceil(seats[i]/3)-2)*12+'px'}}>
          <ParticipantAvatar participant={p} isMe={p.participant_id === myParticipantId} currency={currency} colors={colors} />
        </div>)}
    </div> : <div className="pruvs-table-grid">{ordered.map(p => <ParticipantAvatar key={p.participant_id} participant={p} isMe={p.participant_id === myParticipantId} currency={currency} compact colors={colors} />)}</div>}
    {extraSeats > 0 && <p className="pruvs-table-awaiting">{extraSeats} {t(extraSeats === 1 ? 'place' : 'places')} {t('still available for invited participants.')}</p>}
    <p className="pruvs-table-disclaimer">{t("Payments are reported by participants and may be acknowledged by the owner; neither is bank verification. Amounts update with item selections.")}</p>
  </section>;
}

export function ClosedBillNotice({ canPay = false }) {
  return <div className="pruvs-closed-notice" role="status">
    <CheckCircle2 size={23} aria-hidden="true" />
    <div><strong>{t('Bill closed for splitting')}</strong><p>{canPay ? t('Review payment details below. Closing the split does not confirm every payment.') : t('Everyone’s selections are finalized. Payment confirmations may still be pending.')}</p></div>
  </div>;
}

export function BillJourneySummary({ data, isOwner, onItems }) {
  const people = (data.participants || []).filter(Boolean);
  const colors = participantColors(people);
  const open = data.status === 'open';
  const ordered = [...people].sort((a,b) => Number(b.role === 'owner')-Number(a.role === 'owner'));
  function next(p) {
    if(p.role === 'owner') {
      if(open) return [ClipboardCheck, data.can_close ? 'Review and close bill' : 'Review item allocations'];
      return people.filter(q=>q.role!=='owner').every(q=>q.payment_status==='received') ? [CheckCircle2,'All payments confirmed'] : [Wallet,'Confirm received payments'];
    }
    if(open) return p.selection_confirmed_at ? [CheckCircle2,'Selection confirmed'] : [ClipboardCheck,'Select and confirm items'];
    if(p.payment_status === 'received') return [CheckCircle2,'Owner confirmed receipt'];
    if(p.payment_status === 'paid') return [Clock,'Waiting for owner confirmation'];
    return [Wallet,'Pay and report payment'];
  }
  return <section className="bill-journey" aria-label={t('Bill journey overview')}>
    <div className="bill-journey-title"><ReceiptText size={22}/><div><h3>{t('Bill journey overview')}</h3><small>{t('Everyone’s next step, in one place')}</small></div></div>
    <div className="bill-journey-track" aria-label={t('Bill progress')}>
      {[[Users,'Join',!open||(people.length>0&&people.length>=Number(data.expected_participants_count||people.length))],[ClipboardCheck,'Select items',!open||(data.can_close&&people.filter(p=>p.role!=='owner').every(p=>p.selection_confirmed_at))],[LockKeyhole,'Close bill',!open],[Wallet,'Payment',!open&&people.filter(p=>p.role!=='owner').every(p=>p.payment_status==='received')]].map(([Icon,label,done])=><div key={label} className={'bill-journey-step'+(done?' is-done':'')}><span><Icon size={20}/></span><small>{t(label)}</small></div>)}
    </div>
    <div className="bill-journey-people">{ordered.map((p,i)=>{const [Icon,task]=next(p);const mine=p.participant_id===data.my_participant_id;const owner=p.role==='owner';return <article key={p.participant_id} className={'bill-journey-person'+(owner?' is-owner':'')+(mine?' is-me':'')} style={{...participantStyle(colors,p.participant_id),'--arrival-delay':Math.min(i,7)*55+'ms'}}>
      <span className="bill-journey-face" aria-hidden="true">{initials(p.display_name)}</span>
      <div className="bill-journey-person-main"><strong>{p.display_name || t('Guest')}{mine?' · '+t('You'):''}</strong>{owner&&<small className="table-owner-label"><Crown size={13}/>{t('Owner')}</small>}<span className="bill-journey-task"><Icon size={16}/>{t(task)}</span></div>
      <strong className="bill-journey-amount">{money(p.total,data.currency)}</strong>
    </article>})}</div>
    <div className="bill-journey-actions">{open&&<button type="button" className="secondary" onClick={onItems}><ClipboardCheck size={16}/>{t('Review items')}</button>}<button type="button" className="secondary" onClick={()=>document.getElementById(isOwner?'core-bill-settle':'bill-journey-payment-details')?.scrollIntoView?.({block:'start',behavior:typeof window.matchMedia==='function'&&window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}>{t(isOwner?'View owner controls':'Payment details')} <ArrowRight size={16}/></button></div>
  </section>;
}
