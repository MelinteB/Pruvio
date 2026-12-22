import React from 'react';
import {createPortal} from 'react-dom';
import {ChevronDown} from 'lucide-react';
import './allocationRows.css';
import {groupLines} from '../billGroups';
import { t } from '../i18n';
import {money} from '../api';
import {participantColors,participantStyle,allocationStrike} from '../participant-colors';
import {initials} from './RoundTable';
import {Users,ClipboardList,ClipboardCheck,LockKeyhole,Wallet,CheckCircle2,Clock,Crown,Bell,RotateCcw,Filter,Coins,ExternalLink} from 'lucide-react';

export function journeyState(data) {
  const people=(data.participants||[]).filter(p=>p.role!=='owner');
  const closed=data.status!=='open';
  const joined=Number(data.joined_participants_count??(data.participants||[]).length)>=Number(data.expected_participants_count??(data.participants||[]).length);
  const started=people.some(p=>Number(p.items_count)>0||p.selection_confirmed_at)||Number(data.assigned_total)>0;
  const selected=people.every(p=>Boolean(p.selection_confirmed_at))&&joined&&started;
  const reported=closed&&people.length>0&&people.every(p=>['paid','received'].includes(p.payment_status));
  const received=closed&&people.length>0&&people.every(p=>p.payment_status==='received');
  const completed=[joined,started,selected,closed,reported,received];
  const active=closed?(received?-1:reported?5:4):(!joined?0:!started?1:!selected?2:3);
  return {completed,active};
}
export function BillTimeline({data}) {
 const {completed,active}=journeyState(data);
 const steps=[[Users,'Joined'],[ClipboardList,'Selecting items'],[ClipboardCheck,'Selection confirmed'],[LockKeyhole,'Bill closed'],[Wallet,'Payment reported'],[CheckCircle2,'Payment confirmed by owner']];
 return <section data-complete={completed[5]} className="mobile-bill-timeline" aria-label={t('Bill progress')}><div className="mobile-timeline-line" aria-hidden="true"><span style={{width:(active<0?100:Math.max(0,active-1)/5*100)+'%'}}/></div>{steps.map(([Icon,label],i)=><div key={label} className={'mobile-timeline-step'+(completed[i]?' is-done':'')+(active===i?' is-current':'')} aria-current={active===i?'step':undefined}><span className="mobile-timeline-icon" key={String(completed[i])+'-'+String(active===i)}><Icon size={16} aria-hidden="true"/></span><small>{t(label)}</small></div>)}</section>;
}
export function participantProgress(p,open) {
 if(p.role==='owner')return {label:'Owner',Icon:Crown};
 if(open)return p.selection_confirmed_at?{label:'Selection confirmed',Icon:ClipboardCheck}:Number(p.items_count)>0?{label:'Selecting items',Icon:ClipboardList}:{label:'Awaiting selection',Icon:Clock};
 return p.payment_status==='received'?{label:'Payment confirmed by owner',Icon:CheckCircle2}:p.payment_status==='paid'?{label:'Payment reported',Icon:Wallet}:{label:'Payment pending',Icon:Clock};
}
function Action({Icon,label,onClick,disabled=false}) {return <button type="button" className="mobile-flow-action" title={t(label)} aria-label={t(label)} disabled={disabled} onClick={onClick}><Icon size={18} aria-hidden="true"/><small>{t(label)}</small></button>;}
export function ParticipantShareList({data,isOwner,busy,onAction}) {
 const open=data.status==='open',people=[...(data.participants||[])].sort((a,b)=>Number(b.role==='owner')-Number(a.role==='owner')),colors=participantColors(people);
 return <div className="mobile-share-list">{people.map((p,index)=>{
 const own=p.participant_id===data.my_participant_id,organizer=p.role==='owner',eligible=isOwner&&!organizer&&p.user_id&&p.status==='joined',state=participantProgress(p,open),Icon=state.Icon;
 return <article id={'mobile-share-'+p.participant_id} className={'mobile-share-card'+(organizer?' is-owner':'')} key={p.participant_id} style={{...participantStyle(colors,p.participant_id),'--entry-delay':Math.min(index,6)*55+'ms'}}>
 <span className="mobile-share-avatar" aria-hidden="true">{initials(p.display_name)}</span><div className="mobile-share-info"><strong>{p.display_name||t('Guest')}{own?' · '+t('You'):''}{organizer&&<Crown size={15} aria-hidden="true"/>}</strong><span key={state.label} className={'mobile-share-status status-'+(p.payment_status||'unpaid')}><Icon size={14} aria-hidden="true"/>{t(state.label)}</span>{!organizer&&!open&&<small>{t('Selection confirmed')}: {t(p.selection_confirmed_at?'Yes':'No')}</small>}</div>
 <div className="mobile-share-amount"><strong key={p.total}>{money(p.total,data.currency)}</strong>{data.currency_reference&&p.reference_total!=null&&Number.isFinite(Number(p.reference_total))&&<small>{money(p.reference_total,data.currency_reference.target)}</small>}<small>{t('Items')} {money(p.item_total,data.currency)} · {t('Tip')} {money(p.tip_share,data.currency)}</small></div>
 <div className="mobile-share-actions">{eligible&&p.payment_status!=='received'&&<Action Icon={Bell} label="Send reminder" disabled={busy} onClick={()=>onAction('remind',{participant_id:p.participant_id})}/>}
 {!open&&eligible&&p.payment_status==='paid'&&<Action Icon={CheckCircle2} label="Confirm received" disabled={busy} onClick={()=>onAction('confirm_receipt',{participant_id:p.participant_id})}/>}
 {!open&&eligible&&p.payment_status==='received'&&<Action Icon={RotateCcw} label="Reverse confirmation" disabled={busy} onClick={()=>{if(window.confirm(t('Reverse your acknowledgment? The participant will return to Payment reported.')))onAction('reverse_receipt',{participant_id:p.participant_id});}}/>}
</div></article>})}
 {!open&&<small className="mobile-payment-disclaimer">{t('Payment happens outside Pruvs. Marking paid is your confirmation, not bank verification.')}</small>}</div>;
}
export function OwnerToolbar({settled,busy,active,onSelect}) {
 const controls=[[Coins,'Tip','tip'],[Users,'People','people'],[Wallet,'Currency','currency'],[Bell,'Reminders','reminder'],[settled?RotateCcw:LockKeyhole,settled?'Reopen bill':'Close bill','close']];
 return <div className="mobile-owner-toolbar" role="group" aria-label={t('Owner controls')}>{controls.map(([Icon,label,key])=><button type="button" key={key} className={active===key?'is-active':''} disabled={busy||(settled&&['tip','people'].includes(key))} aria-pressed={['tip','people','close'].includes(key)?active===key:undefined} onClick={()=>onSelect(key)}><Icon size={20} aria-hidden="true"/><small>{t(label)}</small></button>)}</div>;
}
export const itemIsComplete=item=>Number(item.quantity)>0&&Number(item.remaining_quantity)<=.0001;
export const filterUnassigned=(items,enabled)=>items.filter(i=>!enabled||!itemIsComplete(i)).slice().sort((a,b)=>Number(itemIsComplete(a))-Number(itemIsComplete(b)));
export function UnassignedSwitch({checked,count,onChange}) {return <button type="button" className="mobile-unassigned-switch" role="switch" aria-checked={checked} aria-label={t('Only unassigned')} onClick={()=>onChange(!checked)}><Filter size={18} aria-hidden="true"/><strong>{t('Only unassigned')}</strong><small>{count}</small><span className="mobile-switch-track" aria-hidden="true"><span/></span></button>;}
export function allocationGroups(items, pid, onlyUnassigned, equal, ro){
  const unassigned=[], partial=[], mine=[], shared=[], others=[];
  const visible=onlyUnassigned&&!equal?items.filter(i=>!itemIsComplete(i)):items;
  for(const item of groupLines(visible)){
    const people=new Set((item.assignments||[]).filter(a=>Number(a.quantity)>0).map(a=>String(a.participant_id)));
    if(!equal&&!itemIsComplete(item)){
      (people.size?partial:unassigned).push(item);
    }else if(equal||item.shared_item||people.size>1){
      shared.push(item);
    }else{
      (people.has(String(pid))?mine:others).push(item);
    }
  }
  const groups=[[...unassigned,...partial],mine,shared,others];
  const labels=ro?['De împărțit','Alese de mine','Împărțite','Restul produselor']:['Left to split','My items','Shared','Other items'];
  const show=groups.filter(g=>g.length).length>1;
  return groups.flatMap((group,i)=>group.map((item,k)=>({item,heading:show&&k===0?labels[i]:null})));
}

function Initial({assignment,colors,currency,byAmount}){
  const label=assignment.assigned_to?.trim()||'?';
  const portion=byAmount?money(assignment.amount,currency):assignment.quantity;
  const [pos,setPos]=React.useState(null);
  const button=React.useRef(null);
  function show(){
    const b=button.current.getBoundingClientRect();
    const margin=Math.min(134,window.innerWidth/2);
    setPos({left:Math.max(margin,Math.min(window.innerWidth-margin,b.left+b.width/2)),
      top:b.top>80?b.top-6:b.bottom+6,transform:b.top>80?'translate(-50%,-100%)':'translateX(-50%)'});
  }
  React.useEffect(()=>{
    if(!pos)return;
    const hide=()=>setPos(null);
    const outside=e=>{if(!button.current?.contains(e.target))hide()};
    window.addEventListener('scroll',hide,true);
    window.addEventListener('resize',hide);
    document.addEventListener('pointerdown',outside);
    return ()=>{
      window.removeEventListener('scroll',hide,true);
      window.removeEventListener('resize',hide);
      document.removeEventListener('pointerdown',outside);
    };
  },[pos]);
  return <button type="button" ref={button} className="allocation-initial" style={participantStyle(colors,assignment.participant_id)}
    aria-label={label+' · '+portion} onPointerEnter={e=>{if(e.pointerType!=='touch')show()}}
    onPointerLeave={e=>{if(e.pointerType!=='touch')setPos(null)}}
    onFocus={show} onBlur={()=>setPos(null)} onKeyDown={e=>{if(e.key==='Escape')setPos(null)}}
    onClick={e=>{e.preventDefault();e.stopPropagation();show()}}>
    {Array.from(label)[0].toLocaleUpperCase()}
    {pos&&createPortal(<span className="allocation-person-tip" role="tooltip" style={pos}>{label} · {portion}</span>,document.body)}
  </button>;
}

export function AllocationItemName({name,fullyAllocated,item,colors,currency,byAmount}){
  const owners=Array.from(new Map((item?.assignments||[]).filter(a=>Number(a.quantity)>0)
    .map(a=>[a.participant_id,a])).values());
  const style=owners.length&&colors?participantStyle(colors,owners[0].participant_id):{};
  const line=owners.length&&colors?allocationStrike(item,colors):undefined;
  if(owners.length>1&&line){
    for(const shade of ['text','soft']){
      const palette=Object.fromEntries(owners.map(a=>[a.participant_id,{edge:colors[a.participant_id]?.[shade]}]));
      style['--share-'+shade]=allocationStrike(item,palette);
    }
  }
  return <span className="allocation-caption" style={style}>
    {colors&&owners.map(a=><Initial key={a.participant_id} assignment={a} colors={colors}
      currency={currency} byAmount={byAmount||item.shared_item}/>)}
    <strong className={fullyAllocated?'mobile-allocated-name':''}
      style={line?{backgroundImage:fullyAllocated?line:undefined,color:'var(--participant-text)'}:undefined}>
      <span style={owners.length>1&&line?{backgroundImage:'var(--share-ink, var(--share-text))',backgroundClip:'text',WebkitBackgroundClip:'text',color:'transparent'}:undefined}>{name}</span>
    </strong>
  </span>;
}

export function GroupBreakdown({complete,name,render}){
  const [expanded,setExpanded]=React.useState(false);
  const stop=e=>e.stopPropagation();
  return <>
    {!complete&&<button type="button" className="allocation-expand allocation-toggle"
      aria-label={t('Edit')+' '+name} aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>
      <ChevronDown size={16}/>
    </button>}
    {(complete||expanded)&&<div className="allocation-originals" onPointerDown={stop}
      onPointerUp={stop} onPointerMove={stop} onPointerCancel={stop} onLostPointerCapture={stop}>
      {render()}
    </div>}
  </>;
}

export function AllocationItemCard({item,currency,fullyAllocated,colors,editableSelection,children,byAmount}){
  if(!fullyAllocated)return children;
  return <details className="allocation-compact">
    <summary onClick={e=>{
      if(editableSelection&&e.detail>0&&!e.target.closest('.allocation-expand'))e.preventDefault();
    }}>
      <AllocationItemName name={item.name} item={item} colors={colors} currency={currency} byAmount={byAmount} fullyAllocated/>
      <span className="allocation-price">{item.lines&&<small>{item.quantity} × {money(item.unit_price,currency)}</small>}{money(item.total_price,currency)}</span>
      <span className="allocation-expand" onPointerDown={e=>e.stopPropagation()} title={t('Edit')}><ChevronDown size={16}/></span>
    </summary>
    <div className="allocation-controls">{children}</div>
  </details>;
}

// Animate reordering using the last committed positions; no animation changes item data.
export function AllocationItemList({children}) {
 const list=React.useRef(null),previous=React.useRef(new Map()),animations=React.useRef([]);
 React.useLayoutEffect(()=>{
  const root=list.current;if(!root)return;
  animations.current.forEach(animation=>animation.cancel());animations.current=[];
  const origin=root.getBoundingClientRect().top;
  const current=new Map([...root.querySelectorAll('[data-allocation-item]')].map(node=>[node.dataset.allocationItem,{node,top:node.getBoundingClientRect().top-origin,completed:node.dataset.completed}]));
  const old=previous.current;previous.current=current;
  const changed=[...current].some(([id,item])=>old.has(id)&&old.get(id).completed!==item.completed);
  if(!changed||window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
  for(const [id,item] of current){const before=old.get(id);if(!before||typeof item.node.animate!=='function')continue;const distance=before.top-item.top;
   if(Math.abs(distance)<2&&before.completed===item.completed)continue;
   animations.current.push(item.node.animate([{transform:'translateY('+distance+'px)',opacity:before.completed!==item.completed ? 0.68 : 1},{transform:'translateY(0)',opacity:1}],{duration:380,easing:'cubic-bezier(.2,.8,.2,1)'}));
  }
 });
 React.useEffect(()=>()=>animations.current.forEach(animation=>animation.cancel()),[]);
 return <div ref={list} className="mobile-allocation-list">{children}</div>;
}
