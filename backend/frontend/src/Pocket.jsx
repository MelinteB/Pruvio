import {Mark} from './Motion';
import React, {useEffect, useRef, useState} from 'react';
import {Check, Clock3, ReceiptText, Users, X} from 'lucide-react';
import {t} from './i18n';
import {money} from './api';

export function ScanArt({busy=false}) {
  return <svg className={'scan-art'+(busy?' reading':'')} viewBox="0 0 160 148" fill="none" aria-hidden="true">
    <path className="paper-back" d="M37 24H114V132H37Z" fill="var(--tint)"/>
    <path className="paper-front" d="M46 16H122V122L112 117L102 122L92 117L82 122L72 117L62 122L54 117L46 122Z" stroke="var(--action)" strokeWidth="2" fill="var(--surface)"/>
    <g stroke="var(--action)" strokeWidth="3" strokeLinecap="round">
      {['M17 38V14H34','M132 14H146V38','M17 107V132H31','M132 132H146V107'].map((d,i)=><path className="scan-corner" key={d} d={d} pathLength="1" style={{'--order':i}}/>)}
      <path className="scan-rows" d="M59 37H89 M59 54H106 M59 67H97 M59 80H106 M59 99H69 M89 99H106"/>
      <path className="scan-line" d="M26 75H137" strokeWidth="2"/>
    </g>
  </svg>;
}

export function Initial({name}) {
  return <span aria-hidden="true" className="initial">{String(name||'?').trim().split(/\s+/).slice(0,2).map(s=>s[0]).join('').toUpperCase()}</span>;
}

export function ShareItem({item,people,busy,onApply,currency}) {
  const ref=useRef(null);
  const [picked,setPicked]=useState([]);
  const ids=people.map(p=>p.participant_id);
  const selected=ids.filter(id=>picked.includes(id));
  return <>
    <button type="button" disabled={busy} aria-haspopup="dialog" onClick={()=>{setPicked(ids);ref.current.showModal()}}>
      <Users size={16}/> {t('Share item')}
    </button>
    <dialog ref={ref} className="pocket-sheet" aria-label={t('Share item')}>
      <div className="row between"><Mark kind="split"/><strong>{item.name}</strong><button type="button" aria-label={t('Close')} onClick={()=>ref.current.close()}><X size={18}/></button></div>
      <p>{money(item.total_price,currency)} · {t('Choose at least two people')}</p>
      {people.map(({participant_id:id,display_name:name})=><button type="button" className="person-choice" key={id}
        aria-pressed={selected.includes(id)} onClick={()=>setPicked(selected.includes(id)?selected.filter(v=>v!==id):[...selected,id])}>
        <Initial name={name}/>{name}{selected.includes(id)&&<Check size={18}/>}
      </button>)}
      <button type="button" className="primary full" disabled={busy||selected.length<2}
        onClick={()=>{ref.current.close();onApply(selected)}}>{t('Split equally')} · {selected.length}</button>
    </dialog>
  </>;
}

export function Stamps({target,approved,pending,review}) {
  if(target>12)return null;
  return <div className="stamps">{Array.from({length:target},(_,i)=>{
    const state=i<approved?'Approved':i<approved+pending?(review?'Under review':'Submitted'):'Missing';
    const Icon=state==='Approved'?Check:state==='Under review'?Clock3:ReceiptText;
    return <span key={i+state} data-state={state} role="img" aria-label={t(state)} title={t(state)}><Icon size={20}/></span>;
  })}</div>;
}

export function Connection() {
  const [offline,setOffline]=useState(!navigator.onLine);
  const [back,setBack]=useState(false);
  useEffect(()=>{
    let timer;
    function lost(){clearTimeout(timer);setOffline(true);setBack(false)}
    function restored(){setOffline(false);setBack(true);clearTimeout(timer);timer=setTimeout(()=>setBack(false),3000)}
    window.addEventListener('offline',lost);
    window.addEventListener('online',restored);
    return ()=>{clearTimeout(timer);window.removeEventListener('offline',lost);window.removeEventListener('online',restored)};
  },[]);
  return (offline||back)?<div role="status" className="connect-note">{t(offline?'Offline · Check your connection':'Back online')}</div>:null;
}
