import React,{useEffect,useRef,useState} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {Archive,ChevronDown,Users,Store,ScanLine,MoreHorizontal,SlidersHorizontal,UserRound,X,CheckCheck,Clock3,CircleDashed} from 'lucide-react';
import {request,send,money} from './api';
import {t,getLanguage} from './i18n';
import {Title,Message,Spinner,Empty,useLoad,useApp} from './common';
import './bills-manager.css';

const options={
  origin:['Bill ownership',['all','All'],['mine','My bills'],['received','Received bills']],
};
const defaults={status:'open',origin:'all',view:'active',merchant:'',offset:0,expanded:{}};
const visits=new Map();
const date=value=>{const parsed=new Date(value||'');return Number.isNaN(parsed.getTime())?'—':new Intl.DateTimeFormat(getLanguage()==='ro'?'ro-RO':'en-GB',{day:'numeric',month:'short',year:'2-digit'}).format(parsed)};
const url=params=>'/bill-management?'+new URLSearchParams({layout:'groups',...params});

function Filters({state,change}){
  const dialog=useRef(null);
  const [query,setQuery]=useState(state.merchant);
  useEffect(()=>{
    if(query.trim()===state.merchant)return;
    const timer=setTimeout(()=>change({merchant:query.trim()}),300);
    return ()=>clearTimeout(timer);
  },[query,state.merchant]);
  const active=Object.keys(options).filter(k=>defaults[k]!==state[k]);
  const clear=()=>{setQuery('');change(defaults)};
  function fields(){
    return Object.entries(options).map(([k,[label,...list]])=><label key={k}>
      {t(label)}<select value={state[k]} onChange={e=>change({[k]:e.target.value})}>
        {list.map(([value,name])=><option key={value} value={value}>{t(name)}</option>)}
      </select>
    </label>)
  }
  return <>
    <div className="bm-tools">
      <input type="search" maxLength={180} placeholder={t('Search merchants')} aria-label={t('Search merchants')} value={query} onChange={e=>setQuery(e.target.value)}/>
      <div className="bm-wide" aria-label={t('Filters')}>{fields()}</div>
      <button className="bm-filter" aria-haspopup="dialog" onClick={()=>dialog.current.showModal()}><SlidersHorizontal size={17}/>{t('Filters')}{active.length?' · '+active.length:''}</button>
      {(active.length>0||query)&&<button aria-label={t('Clear filters')} title={t('Clear filters')} onClick={clear}><X size={18}/></button>}
    </div>
    {!!active.length&&<small className="bm-selected">{active.map(k=>t(options[k].slice(1).find(([v])=>v===state[k])[1])).join(' · ')}</small>}
    <dialog ref={dialog} className="bm-sheet" aria-label={t('Filters')}>
      <form method="dialog">
        {fields()}
        <button type="button" onClick={clear}>{t('Clear filters')}</button>
        <button className="primary">{t('Done')}</button>
      </form>
    </dialog>
  </>
}

function Pager({offset,size,count,go}){
  if(count<=size&&!offset)return null;
  return <div className="row pager">
    <button disabled={!offset} onClick={()=>go(Math.max(0,offset-size))}>{t('Previous')}</button>
    <small>{Math.min(offset+1,count)}–{Math.min(offset+size,count)} / {count}</small>
    <button disabled={offset+size>=count} onClick={()=>go(offset+size)}>{t('Next')}</button>
  </div>
}

function BillRow({b,view,refresh}){
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[note,setNote]=useState(null);
  const to='/bill/'+encodeURIComponent(b.token);
  const closed=b.status==='settled';
  const [Icon,status]=b.payment_status==='received'?[CheckCheck,'Received · owner confirmed']:b.payment_status==='paid'?[Clock3,'Payment reported']:[CircleDashed,'Payment not reported'];
  const short=b.payment_status==='received'?'Confirmed':b.payment_status==='paid'?'Reported':'Unreported';
  async function organize(state,value){
    if(busy)return;
    setBusy(true);setError('');
    try{
      await send('/history/bill/'+b.session_id,{state,note:value??b.history_note??''},'PATCH');
      setNote(null);await refresh(state!==view);
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  return <article className="bm-row">
    <Link className="bm-link" to={to} title={t('Open bill')}>
      <span>{date(b.created_at)}</span>
      <span>{t(closed?'Closed':'Open')}</span>
      <span aria-label={t('People')+' '+b.joined_participants_count+'/'+b.expected_participants_count}><Users size={14}/>{b.joined_participants_count}/{b.expected_participants_count}</span>
      <strong>{money(b.bill_total,b.currency)}</strong>
      <span title={t('Your share')}><i>{t('Your share')} · </i><UserRound className="bm-person" size={13} aria-hidden="true"/>{money(b.my_total,b.currency)}</span>
      <span data-payment={b.payment_status} title={t(status)}><Icon size={14}/><i>{t(status)}</i><b aria-hidden="true">{t(short)}</b></span>
    </Link>
    <details>
      <summary title={t('Bill actions')} aria-label={t('Bill actions')+' · '+date(b.created_at)}><MoreHorizontal size={19}/></summary>
      <div className="bm-actions">
        <small>{t(status)} · {t(b.role==='owner'?'Created by you':'Shared with you')}{!closed&&b.remaining_total>0?' · '+t('Unassigned amount')+' '+money(b.remaining_total,b.currency):''}</small>
        {b.history_note&&<p>{b.history_note}</p>}
        <Link to={to}>{t('Open bill')}</Link>
        <Link to={to+'?view=people'}>{t('People & Payment')}</Link>
        {b.source_owned&&<Link to={'/receipt/'+b.case_id}>{t('View receipt')}</Link>}
        <button disabled={busy} onClick={()=>setNote(b.history_note||'')}>{t('Personal note')}</button>
        {view!=='active'&&<button disabled={busy} onClick={()=>organize('active')}>{t('Restore')}</button>}
        {view!=='archived'&&<button disabled={busy} onClick={()=>organize('archived')}>{t('Archive')}</button>}
        {view!=='removed'&&<button className="danger" disabled={busy} onClick={()=>{if(window.confirm(t('Remove from my list? Other participants retain their access.')))organize('removed')}}>{t('Remove')}</button>}
        {note!==null&&<div className="bm-note"><label>{t('Personal note')}<textarea maxLength={300} value={note} onChange={e=>setNote(e.target.value)}/></label>
          <button className="primary" disabled={busy} onClick={()=>organize(view,note)}>{t('Save')}</button>
          <button onClick={()=>setNote(null)}>{t('Cancel')}</button></div>}
      </div>
    </details>
    {error&&<Message error={error}/>}
  </article>
}

function Records({params,group,offset,go,refresh}){
  const path=url({...params,offset,page_size:12,group_key:group.key});
  const {data,error,loading,reload}=useLoad(()=>request(path),[path]);
  useEffect(()=>{
    if(!loading&&data&&offset&&offset>=data.count)go(Math.max(0,offset-12));
  },[data,loading,offset]);
  if(loading)return <Spinner/>;
  if(error)return <><Message error={error}/><button onClick={reload}>{t('Retry')}</button></>;
  return <div className="bm-records">
    {data.bills.map(b=>b.status==='unsplit'?
      <article className="bm-row" key={'scan-'+b.case_id}>
        <Link className="bm-link" style={{display:'flex',justifyContent:'space-between',gridColumn:'1/-1',flexWrap:'wrap'}} to={'/receipt/'+b.case_id}>
          <span>{date(b.created_at)}</span>
          <span><ScanLine size={14}/> {getLanguage()==='ro'?'Neîmpărțit':'Not split yet'}</span>
          <strong>{money(b.bill_total,b.currency)}</strong>
        </Link>
      </article>:<BillRow key={b.session_id} b={b} view={params.view} refresh={async moved=>{await reload();if(moved)await refresh()}}/>)}
    <Pager offset={offset} size={12} count={data.count} go={go}/>
  </div>
}

export default function BillsManager(){
  const {key}=useLocation(),{user}=useApp();
  const visit=user.id+':'+key;
  return <Workspace key={visit} visit={visit}/>;
}
function Workspace({visit}){
  const [state,setState]=useState(()=>visits.get(visit)||defaults);
  const {view,status,merchant,origin,offset,expanded}=state;
  const params={view,status,merchant,origin,include_unsplit:true};
  const path=url({...params,offset,page_size:6});
  const {data,loading,error,reload}=useLoad(()=>request(path),[path]);
  useEffect(()=>{
    if(!visits.has(visit)&&visits.size>=16)visits.delete(visits.keys().next().value);
    visits.set(visit,state);
  },[visit,state]);
  useEffect(()=>{
    if(!loading&&data&&offset&&offset>=data.count)setState(s=>({...s,offset:Math.max(0,offset-6),expanded:{}}));
  },[data,loading,offset]);
  function change(patch){setState(s=>({...s,offset:0,expanded:{},...patch}))}
  function expand(next){setState(s=>({...s,expanded:next}))}
  const groups=data?.groups||[];
  return <section className="bill-manager">
    <Title title={t('Bill workspace')} action={<Link className="primary" to="/upload"><ScanLine size={17}/>{t('Scan')}</Link>}/>
    <p className="muted">{getLanguage()==='ro'?'Împărțiri deschise și bonuri încă neîmpărțite.':'Open splits and receipts you haven’t split yet.'}</p>
    <Filters state={state} change={change}/>
    <div className="bm-links">
      <Link to="/history"><Archive size={16}/>{t('Receipt history')}</Link>
      {groups.length>1&&!loading&&<button onClick={()=>expand(groups.every(g=>expanded[g.key]!=null)?{}:Object.fromEntries(groups.map(g=>[g.key,expanded[g.key]??0])))}>
        {t(groups.every(g=>expanded[g.key]!=null)?'Collapse all':'Expand page')}
      </button>}
    </div>
    {loading?<Spinner/>:error?<><Message error={error}/><button onClick={reload}>{t('Retry')}</button></>:<>
      {groups.map(g=>{
        const open=expanded[g.key]!=null;
        return <section key={g.key} className="bm-merchant">
          <h2><button aria-expanded={open} aria-controls={'group-'+g.key} onClick={()=>expand({...expanded,[g.key]:open?null:0})}>
            <Store size={19}/><span>{g.name}<small>{g.count} {t(g.count===1?'bill':'bills')} · {date(g.latest)}</small></span>
            <span>{Object.entries(g.totals).map(([currency,value])=><strong key={currency}>{money(value,currency)}</strong>)}</span>
            <ChevronDown size={17}/>
          </button></h2>
          <div className="bm-group-content" id={'group-'+g.key} hidden={!open}>{open&&<Records params={params} group={g} refresh={reload} offset={expanded[g.key]} go={n=>expand({...expanded,[g.key]:n})}/>}</div>
        </section>
      })}
      {!groups.length&&<Empty>{t('No bills match these filters.')} <Link to="/upload">{t('Scan to create a bill')}</Link></Empty>}
      <Pager offset={offset} size={6} count={data?.count||0} go={n=>change({offset:n})}/>
    </>}
  </section>
}
