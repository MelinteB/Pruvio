import React,{useEffect,useMemo,useState} from 'react';
import {Link} from 'react-router-dom';
import {ArrowUpRight,Archive,Users,ReceiptText,ScanLine,MoreHorizontal,Wallet} from 'lucide-react';
import {request,send,money} from './api';
import {t,getLanguage} from './i18n';
import {Title,Message,Spinner,Empty,useLoad} from './common';
import {Segments} from './ReceiptLibrary';
import './bills-manager.css';

export function groupBillRows(rows){
  const groups=new Map();
  for(const bill of rows||[]){
    const name=String(bill.source_name||'Receipt').trim();
    const key=name.replace(/\s+/g,' ').toLocaleLowerCase();
    if(!groups.has(key))groups.set(key,{key,name,bills:[]});
    groups.get(key).bills.push(bill);
  }
  return [...groups.values()];
}
const formatDate=value=>{const date=new Date(value||'');return Number.isNaN(date.getTime())?'—':new Intl.DateTimeFormat(getLanguage()==='ro'?'ro-RO':'en-GB',{day:'numeric',month:'short',year:'numeric'}).format(date)};

export default function BillsManager(){
  const [view,setView]=useState('active'),[status,setStatus]=useState('all'),[origin,setOrigin]=useState('all');
  const [query,setQuery]=useState(''),[merchant,setMerchant]=useState(''),[offset,setOffset]=useState(0);
  const [busy,setBusy]=useState(null),[actionError,setActionError]=useState(''),[note,setNote]=useState(null);
  useEffect(()=>{const timer=setTimeout(()=>{setOffset(0);setMerchant(query.trim())},350);return()=>clearTimeout(timer)},[query]);
  const {data,error,loading,reload}=useLoad(()=>request('/bill-management?'+new URLSearchParams({offset:String(offset),view,status,origin,merchant})),[offset,view,status,origin,merchant]);
  const groups=useMemo(()=>groupBillRows(data?.bills),[data]);
  useEffect(()=>{if(!loading&&data&&offset>=data.count&&offset)setOffset(Math.max(0,offset-20))},[loading,data,offset]);
  function filter(set,value){set(value);setOffset(0);setNote(null);setActionError('')}
  async function organize(bill,state,value){
    if(busy!==null)return;
    setBusy(bill.session_id);setActionError('');
    try{await send('/history/bill/'+bill.session_id,{state,note:value??bill.history_note??''},'PATCH');setNote(null);await reload()}
    catch(e){setActionError(e.message)}finally{setBusy(null)}
  }
  return <section className="bill-manager">
    <Title title={t('Bill workspace')} action={<Link className="primary" to="/upload"><ScanLine size={17}/>{t('Scan')}</Link>}>{t('Manage splits, participants and payment confirmations.')}</Title>
    <Segments label="Bill visibility" options={ [['active','All'],['archived','Archived'],['removed','Removed']] } value={view} select={v=>filter(setView,v)}/>
    <Segments label="Bill status" options={ [['all','All'],['open','Open'],['settled','Closed']] } value={status} select={v=>filter(setStatus,v)}/>
    <Segments label="Bill ownership" options={ [['all','All'],['mine','My bills'],['received','Received bills']] } value={origin} select={v=>filter(setOrigin,v)}/>
    <div className="library-tools"><input type="search" maxLength={180} placeholder={t('Search merchants')} aria-label={t('Search merchants')} value={query} onChange={e=>setQuery(e.target.value)}/><Link className="secondary" to="/history"><Archive size={16}/>{t('Receipt history')}</Link></div>
    {actionError&&<Message error={actionError}/>}
    {error&&<><Message error={error}/><button onClick={reload}>{t('Retry')}</button></>}
    {loading?<Spinner/>:!error&&data&&<>
      {groups.map(group=><section className="bill-merchant" key={group.key}>
        <header><span className="bill-merchant-icon"><ReceiptText size={21}/></span><h2>{group.name}</h2><small>{group.bills.length} · {t('On this page')}</small></header>
        {group.bills.map(b=>{
          const to='/bill/'+encodeURIComponent(b.token),owned=b.role==='owner',closed=b.status==='settled';
          return <article className="bill-manager-row" key={b.session_id}>
            <Link className="bill-manager-link" to={to}><div><strong>{t(closed?'Closed':'Open')} · {formatDate(b.created_at)}</strong><small>{t(owned?'Created by you':'Shared with you')} · <Users size={14}/> {b.joined_participants_count}/{b.expected_participants_count}</small></div><div><strong>{money(b.bill_total,b.currency)}</strong><small>{t('Your share')} · {money(b.my_total,b.currency)}</small></div><ArrowUpRight size={17}/></Link>
            {!closed&&b.remaining_total>0&&<small className="bill-manager-unassigned">{t('Unassigned amount')} · {money(b.remaining_total,b.currency)}</small>}
            <small className="bill-manager-payment">{t('Your payment status')} · {t(b.payment_status==='received'?'Receipt confirmed':b.payment_status==='paid'?'Payment reported':'Payment not reported')}</small>
            {b.history_note&&<p className="bill-manager-note">{b.history_note}</p>}
            <div className="bill-manager-actions"><Link className="secondary" to={to}>{t('Open bill')}</Link><Link className="secondary" to={to+'?view=people'}><Wallet size={15}/>{t('People & Payment')}</Link>
              <details><summary aria-label={t('Bill actions')}><MoreHorizontal size={20}/></summary><div>
                {owned&&<Link className="secondary" to={'/receipt/'+b.case_id}>{t('View receipt')}</Link>}
                <button disabled={busy!==null} onClick={()=>setNote({id:b.session_id,value:b.history_note||''})}>{t('Personal note')}</button>
                {view!=='active'&&<button disabled={busy!==null} onClick={()=>organize(b,'active')}>{t('Restore')}</button>}
                {view!=='archived'&&<button disabled={busy!==null} onClick={()=>organize(b,'archived')}>{t('Archive')}</button>}
                {view!=='removed'&&<button className="danger" disabled={busy!==null} onClick={()=>{if(window.confirm(t('Remove from my list? Other participants retain their access.')))organize(b,'removed')}}>{t('Remove')}</button>}
              </div></details>
            </div>
            {note?.id===b.session_id&&<div className="bill-manager-note-editor"><label>{t('Personal note')}<textarea maxLength={300} value={note.value} onChange={e=>setNote({...note,value:e.target.value})}/></label><div className="row"><button className="primary" disabled={busy!==null} onClick={()=>organize(b,view,note.value)}>{t('Save')}</button><button onClick={()=>setNote(null)}>{t('Cancel')}</button></div></div>}
          </article>
        })}
      </section>)}
      {!groups.length&&<Empty>{t('No bills match these filters.')} <Link to="/upload">{t('Scan to create a bill')}</Link></Empty>}
      {data.count>20&&<div className="row pager"><button disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-20))}>{t('Previous')}</button><span>{offset+1}–{Math.min(offset+20,data.count)} {t('of')} {data.count}</span><button disabled={offset+20>=data.count} onClick={()=>setOffset(offset+20)}>{t('Next')}</button></div>}
    </>}
  </section>;
}
