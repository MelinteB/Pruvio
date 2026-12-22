import React from 'react';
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
export function AllocationItemName({name,fullyAllocated,item,colors}) {
  const strike=fullyAllocated&&item&&colors&&allocationStrike(item,colors);
  const style=strike?{textDecoration:'none',backgroundImage:strike,backgroundPosition:'center',
    backgroundSize:'100% 2px',backgroundRepeat:'no-repeat',boxDecorationBreak:'clone',WebkitBoxDecorationBreak:'clone'}:undefined;
  const assigned=Array.from(new Map((item?.assignments||[]).filter(a=>Number(a.quantity)>0)
    .map(a=>[a.participant_id,a])).values());
  return <>{strike&&assigned.map(a=>{
    const label=a.assigned_to?.trim()||'?';
    return <span key={a.participant_id} title={label} aria-label={label} role="img"
      style={{...participantStyle(colors,a.participant_id),display:'inline-grid',placeItems:'center',
        verticalAlign:'middle',width:'1.55rem',height:'1.55rem',marginInlineEnd:4,
        background:'var(--participant-soft)',color:'var(--participant-text)',border:'2px solid var(--participant-edge)',
        borderRadius:'50%',fontSize:13,fontWeight:750,lineHeight:1}}>
      {Array.from(label)[0].toLocaleUpperCase()}
    </span>;
  })}<strong className={fullyAllocated?'mobile-allocated-name':''} style={style}>{name}</strong></>;
}

export function AllocationItemCard({item,currency,fullyAllocated,firstCompleted,colors,editableSelection,children}) {
  return <div data-allocation-item={item.item_id} data-completed={String(fullyAllocated)} className={fullyAllocated?'mobile-completed-item':'mobile-pending-item'}>
    {fullyAllocated&&firstCompleted&&<div className="mobile-completed-heading"><CheckCircle2 size={16} aria-hidden="true"/>{t('Completed items')}</div>}
    {fullyAllocated&&!editableSelection?<details key={item.item_id} className="mobile-completed-details">
      <summary><CheckCircle2 size={16} aria-hidden="true"/>
        <div style={{minWidth:0,overflowWrap:'anywhere'}}>
          <AllocationItemName name={item.name} item={item} colors={colors} fullyAllocated/>
          <div className="assignment-tags" style={{display:'flex',flexWrap:'wrap',gap:4}}>
            {colors&&item.assignments?.map(a=><span className="badge participant-assignment"
              key={a.assignment_id??a.participant_id} style={participantStyle(colors,a.participant_id)}>{a.assigned_to}</span>)}
          </div>
        </div>
        <span>{money(item.total_price,currency)}</span><small>{t('Edit')}</small>
      </summary>{children}
    </details>:children}
  </div>;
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
