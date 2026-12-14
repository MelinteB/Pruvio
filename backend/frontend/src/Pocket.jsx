import {Mark} from './Motion';
import React, {useEffect, useRef, useState} from 'react';
import {Check, Clock3, ReceiptText, Users, X} from 'lucide-react';
import {t} from './i18n';
import {money} from './api';

export function ScanArt({busy=false}) {
  return <svg className={'scan-art'+(busy?' reading':'')} viewBox="0 0 160 148" fill="none" aria-hidden="true">
    <circle cx="80" cy="74" r="67" fill="#438aff" opacity=".22"/>
    <g transform="rotate(10 80 74)">
      <path d="M43 23H117V125L108 119 99 125 90 119 81 125 72 119 63 125 54 119 43 125Z" fill="white"/>
      <path d="M57 61H99M57 73H91M57 85H103M57 99H69" stroke="#9ebcfc" strokeWidth="5" strokeLinecap="round"/>
      <path d="M57 41H73M85 99H102" stroke="#1857db" strokeWidth="7" strokeLinecap="round"/>
    </g>
    <path d="M22 44V26Q22 18 30 18H48M112 18H130Q138 18 138 26V44M22 104V122Q22 130 30 130H48M112 130H130Q138 130 138 122V104" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/>
    <path className="beam" d="M14 75H146" stroke="#26e9bd" strokeWidth="5" strokeLinecap="round"/>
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
