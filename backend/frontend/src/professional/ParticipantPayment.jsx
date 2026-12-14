import React,{useEffect,useRef,useState} from 'react';
import {Wallet,ClipboardCheck,Clock,CheckCircle2,ExternalLink,Copy,RotateCcw} from 'lucide-react';
import {money} from '../api';
import {t} from '../i18n';

export default function ParticipantPayment({data,mine,busy,onAction,onCopy,focusRequest=''}){
 const [tool,setTool]=useState('');
 const panelRef=useRef(null);
 const settled=['settled','closed'].includes(data.status);
 const reported=mine?.payment_status==='paid',received=mine?.payment_status==='received';
 const payment=settled?data.owner_payment_details:null;
 const link=payment?.payment_link||payment?.revolut_payment_link;
 const linkMethod=payment?.payment_link?'payment_link':'revolut';
 const canReport=settled&&!reported&&!received;
 useEffect(()=>{if(!settled||reported||received)setTool('');},[settled,reported,received]);
 useEffect(()=>{if(focusRequest&&canReport)setTool('pay');},[focusRequest,canReport]);
 useEffect(()=>{if(!focusRequest)return;const frame=window.requestAnimationFrame(()=>{panelRef.current?.scrollIntoView?.({block:'start',behavior:window.matchMedia?.('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});panelRef.current?.focus?.({preventScroll:true});});return()=>window.cancelAnimationFrame(frame);},[focusRequest]);
 if(!mine||mine.role==='owner')return null;
 const state=!settled?'Waiting for the owner to close the bill':received?'Payment confirmed by owner':reported?'Payment reported':'Payment pending';
 const StateIcon=received?CheckCircle2:reported?ClipboardCheck:Clock;
 return <section id="participant-payment-options" ref={panelRef} tabIndex={-1} className="participant-payment-panel" aria-label={t('Your payment')}>
  <div className="participant-payment-heading"><span className="participant-payment-symbol"><Wallet size={22} aria-hidden="true"/></span><div><h3>{t('Your payment')}</h3><span role="status" className={'participant-payment-state'+(received?' is-received':'')}><StateIcon size={15} aria-hidden="true"/>{t(state)}</span></div><strong>{money(mine.total,data.currency)}</strong></div>
  <div className="participant-payment-actions">
   <button type="button" className="primary" disabled={!settled||busy||received||reported} aria-expanded={tool==='pay'} onClick={()=>setTool(v=>v==='pay'?'':'pay')}><Wallet size={19}/>{t('Pay')}</button>
   <button type="button" className="secondary" disabled={!canReport||busy} aria-expanded={tool==='report'} onClick={()=>setTool(v=>v==='report'?'':'report')}><ClipboardCheck size={19}/>{t('I paid')}</button>
  </div>
  {!settled&&<p>{t('The payment buttons unlock automatically when the bill owner closes the bill.')}</p>}
  {settled&&reported&&<><p>{t('Waiting for owner confirmation')}</p><button className="secondary participant-withdraw" type="button" disabled={busy} onClick={()=>{if(window.confirm(t('Withdraw your payment report? The owner will be notified.')))onAction('withdraw_payment');}}><RotateCcw size={16}/>{t('Withdraw my payment report')}</button></>}
  {settled&&received&&<p>{t('The owner acknowledged receipt. Contact the owner if you need this confirmation reversed.')}</p>}
  {settled&&!reported&&!received&&tool==='pay'&&<div className="participant-payment-body">
    {link&&<a className="primary full" href={link} target="_blank" rel="noreferrer" onClick={()=>onAction('payment',{method:linkMethod,paid:false})}>{t(payment?.payment_link?'Open payment link':'Open Revolut')}<ExternalLink size={16}/></a>}
    {payment?.iban&&<details open><summary>{t('Use bank transfer')}</summary>{[[t('Recipient'),payment.recipient_name],['IBAN',payment.iban],[t('Bank'),payment.bank_name],['BIC',payment.bic],[t('Reference'),payment.payment_note]].filter(([,v])=>v).map(([k,v])=><div key={k} className="bank-field"><small>{k}</small><span>{v}</span><button type="button" aria-label={t('Copy')+' '+k} onClick={()=>onCopy(v)}><Copy size={16}/></button></div>)}</details>}
    {!link&&!payment?.iban&&<p>{t('The owner has not added payment details yet.')}</p>}
    <button className="secondary full" type="button" disabled={busy} onClick={()=>setTool('report')}><ClipboardCheck size={17}/>{t('I paid')}</button>
   </div>}
  {canReport&&tool==='report'&&<div className="participant-payment-body"><strong>{t('How did you pay?')}</strong><p>{t('Only report payment after you have actually paid the bill owner.')}</p>
   <button type="button" disabled={busy} className="secondary full" onClick={()=>onAction('payment',{method:'bank_transfer',paid:true})}>{t('I paid by bank transfer')}</button>
   {link&&<button type="button" disabled={busy} className="secondary full" onClick={()=>onAction('payment',{method:linkMethod,paid:true})}>{t(payment?.payment_link?'I paid via payment link':'I paid by Revolut')}</button>}
   <button type="button" disabled={busy} className="secondary full" onClick={()=>onAction('payment',{method:'cash',paid:true})}>{t('I paid in cash')}</button></div>}
  {settled&&!received&&<small>{t('Payment happens outside Pruvs. Marking paid is your confirmation, not bank verification.')}</small>}
 </section>;
}
