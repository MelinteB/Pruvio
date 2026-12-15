import React, {useState} from 'react';
import {Copy, MessageCircle, UserRoundPlus} from 'lucide-react';
import {t} from './i18n';
import {copy, money} from './api';
import {Initial} from './Pocket';
import './bill-contacts.css';

function Contact({person, currency, link, closed, children}) {
  const [feedback, setFeedback] = useState('');
  const digits=String(person.phone_number||'').replace(/\D/g,'').replace(/^00/,'');
  const phone=/^[1-9]\d{6,14}$/.test(digits)?digits:'';
  const name=person.display_name||t('Guest');
  const message=t('Hi')+' '+name+'! '+t('Here is our shared bill on Pruvs.')+' '+link;
  const body=encodeURIComponent(message);
  const state=person.role==='owner'?'Owner':person.payment_status==='received'?'Owner confirmed receipt':
    person.payment_status==='paid'?'Payment reported':closed?'Awaiting payment':'Current share';
  async function copyMessage(){
    try{await copy(message);setFeedback('copied')}
    catch{setFeedback('manual')}
  }
  return <div className="bill-contact-row" role="group" aria-label={name}>
    <div className="contact-person"><Initial name={name}/><div className="grow">
      <strong>{name}</strong><small>{money(person.total,currency)} · {t(state)}</small>
    </div></div>
    {!phone&&<small>{t('Choose the recipient in WhatsApp or copy the message.')}</small>}
    <div className="contact-actions">
      <a className="secondary" target="_blank" rel="noopener noreferrer" href={'https://wa.me/'+phone+'?text='+body}><MessageCircle size={16}/>WhatsApp</a>
      {phone&&<a className="secondary" href={'sms:+'+phone+'?body='+body}>SMS</a>}
      <button type="button" className="secondary contact-copy" onClick={copyMessage}><Copy size={16}/>{t('Copy message')}</button>
    </div>
    {feedback==='copied'&&<small role="status">{t('Copied to clipboard.')}</small>}
    {feedback==='manual'&&<label className="contact-fallback">{t('Clipboard unavailable. Select and copy the displayed text.')}
      <textarea readOnly rows={4} value={message} onFocus={e=>e.target.select()}/>
    </label>}
    {children}
  </div>;
}

export default function BillContacts({data, link, onInvite, onIncrease, busy, children}){
  const others=data.participants.filter(p=>p.participant_id!==data.my_participant_id);
  const full=data.joined_participants_count>=data.expected_participants_count;
  const closed=data.status!=='open';
  const action=full?onIncrease:onInvite;
  function reveal(event){
    const panel=event.currentTarget;
    if(!panel.open)return;
    const first=panel.querySelector('.bill-message-list > :first-child');
    if(first&&first.getBoundingClientRect().bottom>window.innerHeight-94){
      first.scrollIntoView?.({block:'center',behavior:window.matchMedia?.('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
    }
  }
  return <details className="mobile-contact-details" onToggle={reveal}>
    <summary>{t('Contact participants')}</summary>
    <div className="bill-message-list">
      {!others.length&&<div className="contact-empty">
        <p>{t(closed?'There are no other participants on this bill.':'No one else has joined this bill yet.')}</p>
        {!closed&&full&&!action&&data.allocation_mode==='equal'&&<p>{t('Switch back to item selection before changing participants.')}</p>}
        {!closed&&action&&<button type="button" className="secondary" disabled={busy} onClick={action}>
          <UserRoundPlus size={17}/>{t(full?'Increase people count':'Invite more')}
        </button>}
      </div>}
      {others.map(p=><Contact key={p.participant_id} person={p} currency={data.currency} closed={closed} link={link}>
        {children?.(p)}
      </Contact>)}
    </div>
  </details>;
}
