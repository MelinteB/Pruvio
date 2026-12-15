import { t } from '../i18n';
import {participantColors, participantStyle} from '../participant-colors';
import React from 'react';
import { CheckCircle2, Users, UserRoundPlus, ReceiptText, Crown, ClipboardCheck, Wallet, Clock, ArrowRight, LockKeyhole } from 'lucide-react';
import { money } from '../api';
import './bill-mobile-flow.css';

export function initials(name) {
  const words = String(name || 'Guest').trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words.at(-1)[0] : words[0]?.slice(0, 2) || 'G').toUpperCase();
}

function ParticipantAvatar({ participant, isMe, currency, compact = false, colors = {} }) {
  const paid = participant.payment_status === 'received';
  const className = ['gather-table-person', paid && 'is-paid', participant.role === 'owner' && 'is-owner', isMe && 'is-me', compact && 'is-compact'].filter(Boolean).join(' ');
  return <div className={className} style={participantStyle(colors, participant.participant_id)}>
    <div className="gather-table-face" aria-hidden="true">{initials(participant.display_name)}{paid && <CheckCircle2 size={14} className="gather-table-paid-icon" />}</div>
    <strong>{participant.display_name || t('Guest')}{isMe ? ' (' + t('you') + ')' : ''}</strong>
    {participant.role === 'owner' && <small className="table-owner-label"><Crown size={12}/>{t('Owner')}</small>}
    
    <small>{money(participant.total, currency)}</small>
  </div>;
}

export default function RoundTable({ participants = [], myParticipantId, expectedCount = 0, currency = 'RON', status = 'open', onInvite }) {
  const people = participants.filter(Boolean);
  const colors = participantColors(people);
  const extraSeats = Math.max(0, Number(expectedCount || 0) - people.length);
  const useRing = people.length <= 8;
  const ordered = [...people].sort((a,b) => Number(b.role === 'owner') - Number(a.role === 'owner'));
  // Read grid offsets before paint. Cap motion within each seat so labels never cross.
  const scene=React.useRef(null);
  const previous=React.useRef(new Map());
  const order=JSON.stringify(ordered.map(p=>p.participant_id));
  React.useLayoutEffect(()=>{
    const next=new Map();
    const reduce=window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    for(const node of scene.current?.querySelectorAll('[data-seat]')||[]){
      const id=node.dataset.seat;
      const pos=[node.offsetLeft,node.offsetTop];
      const last=previous.current.get(id);
      next.set(id,pos);
      if(!last||reduce||!node.animate)continue;
      const [x,y]=last.map((v,i)=>Math.sign(v-pos[i])*6);
      if(x||y)node.animate([{transform:'translate('+x+'px,'+y+'px)',opacity:.65},{transform:'none',opacity:1}],{duration:240,easing:'ease-out'});
    }
    previous.current=next;
  },[order]);
  const seats = [2,8,4,6,1,3,7,9];
  return <section className="gather-table-panel" aria-label={t("Participant table view" )}>
    <div className="gather-table-heading">
      <div><h3>{t('At the table')}</h3></div>
      <div className="row wrap"><span className="gather-table-count"><Users size={15} /> {people.length} {t('joined')}</span>{typeof onInvite === 'function' && status === 'open' && <button type="button" className="pruvs-invite-table-btn" onClick={onInvite}><UserRoundPlus size={16}/> {t("Invite more")}</button>}</div>
    </div>
    {useRing ? <div ref={scene} className="gather-table-scene">
      <svg className="seat-lines" aria-hidden="true" viewBox="0 0 90 90" preserveAspectRatio="none">
        {ordered.map((p,i)=><path key={p.participant_id} pathLength="1" d={'M45 45L'+(15+30*((seats[i]-1)%3))+' '+(15+30*Math.floor((seats[i]-1)/3))}/>)}
      </svg>
      <div className="gather-table-center" aria-hidden="true">
        <ReceiptText size={25} /><strong>{status === 'open' ? t('Sharing') : t('Closed')}</strong>
      </div>
      {ordered.map((p,i) => <div key={p.participant_id} data-seat={p.participant_id} className="gather-table-position" style={{'--seat-row':Math.ceil(seats[i]/3), '--seat-col':(seats[i]-1)%3+1, '--arrival-delay': Math.min(i,7)*65+'ms', '--seat-dx': ((seats[i]-1)%3-1)*24+'px', '--seat-dy': (Math.ceil(seats[i]/3)-2)*24+'px'}}>
          <ParticipantAvatar participant={p} isMe={p.participant_id === myParticipantId} currency={currency} colors={colors} />
        </div>)}
    </div> : <div className="gather-table-grid">{ordered.map(p => <ParticipantAvatar key={p.participant_id} participant={p} isMe={p.participant_id === myParticipantId} currency={currency} compact colors={colors} />)}</div>}
    {extraSeats > 0 && <p className="gather-table-awaiting">{extraSeats} {t(extraSeats === 1 ? 'place' : 'places')} {t('still available for invited participants.')}</p>}
  </section>;
}

export function ClosedBillNotice({ canPay = false }) {
  return <div className="pruvs-closed-notice" role="status">
    <CheckCircle2 size={23} aria-hidden="true" />
    <div><strong>{t('Bill closed for splitting')}</strong><p>{canPay ? t('Review payment details below. Closing the split does not confirm every payment.') : t('Everyone’s selections are finalized. Payment confirmations may still be pending.')}</p></div>
  </div>;
}
