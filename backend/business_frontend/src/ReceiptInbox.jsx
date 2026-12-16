import React,{useEffect,useRef,useState} from 'react';
import {ReceiptText,ShieldCheck,CheckCircle2,X,RefreshCw,AlertCircle,Eye} from 'lucide-react';
import {useBusinessLanguage} from './i18n.jsx';
import InlineError from './InlineError.jsx';
import './receipt-inbox.css';
import './receipt-packages-v0618.css';
const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
async function call(path,token,body){
  const response=await fetch(API+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,Accept:'application/json',...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store'});
  const data=await response.json().catch(()=>({}));
  if(response.status===401)window.dispatchEvent(new Event('pruvs-business-auth-expired'));
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:data.detail?.message||'Request failed ('+response.status+')');
  return data;
}
export const fetchReceiptPackages=token=>call('/v1/merchant/claims/packages',token);
const cash=(amount,currency='RON')=>(Number(amount||0)/100).toLocaleString('ro-RO',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+currency;
const payload=pack=>({program_id:pack.program_id,consumer_id:pack.consumer_id,claim_ids:pack.items.map(item=>item.claim_id)});
export default function ReceiptInbox(props){return <ReceiptPackageInbox key={props.token} {...props}/>;}
function ReceiptPackageInbox({token,onChange}){
  const {t}=useBusinessLanguage();
  const [view,setView]=useState('pending');
  const [packages,setPackages]=useState([]),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false);
  const [query,setQuery]=useState(''),[search,setSearch]=useState(''),[offset,setOffset]=useState(0),[total,setTotal]=useState(0),[next,setNext]=useState(null);
  const revision=useRef(0);
  const [error,setError]=useState(''),[message,setMessage]=useState('');
  const [review,setReview]=useState(null),[index,setIndex]=useState(0),[previews,setPreviews]=useState({});
  const [seen,setSeen]=useState({}),[loaded,setLoaded]=useState({}),[summary,setSummary]=useState(false),[reason,setReason]=useState('');
  const closeRef=useRef(null);
  async function refresh(){
    const id=++revision.current;setLoading(true);
    try{
      const data=await call('/v1/merchant/claims/packages/page?offset='+offset+'&q='+encodeURIComponent(search),token);
      if(!Array.isArray(data?.rows)||!Number.isSafeInteger(data.count))throw Error('Invalid receipt queue response');
      if(id===revision.current){
        if(!data.rows.length&&offset>0){setOffset(Math.max(0,offset-5));return}
        setPackages(data.rows);setTotal(data.count);setNext(data.next_offset);setError('');
      }
    }catch(e){if(id===revision.current){setPackages([]);setTotal(0);setNext(null);setError(e.message)}}finally{if(id===revision.current)setLoading(false)}
  }
  useEffect(()=>{refresh();return()=>{revision.current++}},[token,offset,search]);
  useEffect(()=>{
    if(!review)return;
    const previous=document.activeElement;closeRef.current?.focus();
    return()=>previous?.focus?.();
  },[review]);
  const claimId=review?.items[index]?.claim_id;
  const evidence=previews[claimId];
  const [attempt,retry]=useState(0);
  function retryEvidence(){
    setPreviews(current=>({...current,[claimId]:undefined}));
    setLoaded(current=>({...current,[claimId]:false}));
    retry(n=>n+1);
  }
  useEffect(()=>{
    if(!review||summary||!claimId||previews[claimId])return;
    let active=true;setBusy(true);setError('');
    call('/v1/merchant/claims/packages/'+encodeURIComponent(claimId)+'/evidence',token,payload(review))
      .then(data=>{if(active)setPreviews(current=>({...current,[claimId]:data}))})
      .catch(e=>{if(active)setError(e.message)})
      .finally(()=>{if(active)setBusy(false)});
    return()=>{active=false};
  },[review,claimId,summary,token,attempt]);
  function open(pack){setReview(pack);setIndex(0);setPreviews({});setSeen({});setLoaded({});setSummary(false);setReason('');setError('');}
  function checked(){
    if(!loaded[claimId]||busy)return;
    setSeen(current=>({...current,[claimId]:true}));
    if(index+1<review.items.length)setIndex(index+1);else setSummary(true);
  }
  async function decide(action){
    if(!review||busy||review.items.some(item=>!seen[item.claim_id]))return;
    if(action==='reject'&&reason.trim().length<3){setError(t('Enter a reason for rejecting this package.'));return;}
    setBusy(true);setError('');
    try{
      const result=await call('/v1/merchant/claims/packages/'+action,token,{...payload(review),...(action==='reject'?{reason:reason.trim()}:{})});
      setReview(null);
      setMessage(t(result.reward_awarded?'Package approved. The customer voucher is now available in Core.':'Package rejected. The customer can see the reason in Core.'));
      await refresh();onChange?.();
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  const ready=packages.filter(pack=>pack.ready_for_review);
  return <section className="panel merchant-receipt-inbox">
    <div className="row" role="group" aria-label={t('Receipt review views')}>
      <button type="button" className={'btn '+(view==='pending'?'primary':'outline')} aria-pressed={view==='pending'} disabled={busy||!!review} onClick={()=>setView('pending')}>{t('Awaiting review')}</button>
      <button type="button" className={'btn '+(view==='history'?'primary':'outline')} aria-pressed={view==='history'} disabled={busy||!!review} onClick={()=>setView('history')}>{t('Completed history')}</button>
    </div>
    {view==='history'?<CompletedHistory token={token}/>:<>
    <div className="panel-heading"><h2>{t('Review receipt packages')}</h2><span>{t('{count} ready on this page',{count:ready.length})}</span></div>
    <div className="receipt-inbox-intro"><ReceiptText size={20}/><p>{t('Customers submit their receipts directly. Review the complete package, then approve the voucher or reject it with a reason.')}</p></div>
    {error&&!review&&<InlineError className="receipt-inbox-error" message={error} onDismiss={()=>setError('')}/>}
    {message&&<p role="status" className="receipt-inbox-success"><CheckCircle2 size={16}/>{message}</p>}
    <button type="button" className="btn subtle" disabled={busy||loading} onClick={refresh}><RefreshCw size={16}/>{t('Refresh requests')}</button>
    <form className="row" onSubmit={e=>{e.preventDefault();setOffset(0);setSearch(query.trim())}}>
      <input aria-label={t('Search receipt packages')} placeholder={t('Program, location, customer or receipt reference')} value={query} maxLength={120} onChange={e=>setQuery(e.target.value)}/>
      <button className="btn outline" type="submit" disabled={busy}>{t('Search')}</button>
      {search&&<button type="button" className="btn subtle" onClick={()=>{setQuery('');setSearch('');setOffset(0)}}>{t('Clear')}</button>}
    </form>
    <div className="pruvs-receipt-packages" aria-label={t('Complete receipt packages')}>
      {loading?<p role="status">{t('Loading receipt packages…')}</p>:packages.length?packages.map(pack=><section className="pruvs-receipt-package" key={pack.program_id+'-'+pack.consumer_id}>
        <header><strong>{pack.program_title}</strong><small>{t('Customer {customer} · {count} of {required} receipts collected',{customer:pack.consumer_label,count:pack.pending_count,required:pack.remaining})}</small></header>
        <div className="receipt-package-summary"><span className={'pill '+(pack.ready_for_review?'good':'')}>{t(pack.blocked?'Package needs support review':pack.ready_for_review?'Ready for review':'Collecting receipts')}</span><strong>{cash(pack.items.reduce((total,item)=>total+item.amount_minor,0),pack.currency)}</strong></div>
        <button type="button" className="btn primary" disabled={busy||!pack.ready_for_review} onClick={()=>open(pack)}><Eye size={17}/>{t(pack.ready_for_review?'Review package':'Waiting for remaining receipts')}</button>
      </section>):<p>{t('No receipt packages are awaiting review.')}</p>}
    </div>
    {!loading&&!error&&<div className="row" style={{justifyContent:'space-between',alignItems:'center',flexWrap:'wrap'}}>
      <button type="button" className="btn outline" disabled={busy||offset===0} onClick={()=>setOffset(n=>Math.max(0,n-5))}>{t('Previous')}</button>
      <small>{total?offset+1:0}–{Math.min(offset+packages.length,total)} / {total}</small>
      <button type="button" className="btn outline" disabled={busy||next==null} onClick={()=>setOffset(next)}>{t('Next')}</button>
    </div>}
    {review&&<div className="receipt-inbox-overlay" role="presentation">
      <section className="receipt-inbox-dialog" role="dialog" aria-modal="true" aria-label={t('Receipt package review')} onKeyDown={event=>{if(event.key==='Escape'&&!busy)setReview(null)}}>
        <header><div><small>{t('COMPLETE PACKAGE REVIEW')}</small><h2>{review.program_title}</h2><p>{t(summary?'All receipts reviewed':'Receipt {current} of {total}',{current:index+1,total:review.items.length})}</p></div><button ref={closeRef} type="button" disabled={busy} aria-label={t('Close review')} onClick={()=>setReview(null)}><X size={20}/></button></header>
        <div className="receipt-inbox-body">
          {error&&<InlineError className="receipt-inbox-error" message={error} onDismiss={()=>setError('')}/>}
          {summary?<>
            <ul className="receipt-package-checked">{review.items.map((item,i)=><li key={item.claim_id}><CheckCircle2 size={18}/>{t('Receipt {number}',{number:i+1})}<strong>{cash(item.amount_minor,review.currency)}</strong></li>)}</ul>
            <p>{t('Approve only if every receipt matches your completed sale records. Approval unlocks one customer voucher.')}</p>
            <label>{t('Reason if rejecting')}<input maxLength={300} value={reason} onChange={event=>setReason(event.target.value)} placeholder={t('Example: Receipt does not match this location')}/></label>
          </>:evidence?<>
            <div className="receipt-inbox-meta"><div><small>{t('Merchant on receipt')}</small><strong>{evidence.merchant_label}</strong></div><div><small>{t('Receipt amount')}</small><strong>{cash(evidence.amount_minor,evidence.currency)}</strong></div><div><small>{t('Receipt date')}</small><strong>{evidence.receipt_date||t('Not captured')}</strong></div></div>
            <div className="receipt-inbox-photo"><img key={claimId} alt={t('Receipt {number} for review',{number:index+1})} src={'data:image/jpeg;base64,'+evidence.image_base64} onLoad={()=>setLoaded(current=>({...current,[claimId]:true}))} onError={()=>{setLoaded(current=>({...current,[claimId]:false}));setError(t('The receipt image could not be loaded.'))}}/></div>
            <p className="receipt-inbox-warning"><ShieldCheck size={18}/>{t('Compare the merchant, date and amount with your sale records before continuing.')}</p>
          </>:busy?<p role="status">{t('Loading receipt…')}</p>:null}
          {!summary&&!busy&&!loaded[claimId]&&<button type="button" className="btn outline" onClick={retryEvidence}>{t('Retry receipt')}</button>}
        </div>
        <footer>{summary?<>
          <button type="button" className="btn outline" disabled={busy} onClick={()=>{setPreviews({});setLoaded({});setSeen({});setSummary(false);setIndex(0)}}>{t('Review again')}</button>
          <button type="button" className="btn outline" disabled={busy} onClick={()=>decide('reject')}>{t('Reject package')}</button>
          <button type="button" className="btn primary" disabled={busy} onClick={()=>decide('approve')}><ShieldCheck size={17}/>{t(busy?'Processing…':'Approve entire package')}</button>
        </>:<>
          {index>0&&<button type="button" className="btn outline" disabled={busy} onClick={()=>setIndex(index-1)}>{t('Previous receipt')}</button>}
          <button type="button" className="btn primary" disabled={busy||!loaded[claimId]} onClick={checked}><CheckCircle2 size={17}/>{t(index+1===review.items.length?'Receipt checked · Finish review':'Receipt checked · Next')}</button>
        </>}</footer>
      </section>
    </div>}
    </>}
  </section>;
}

function CompletedHistory({token}){
 const {t}=useBusinessLanguage();
 const [query,setQuery]=useState(''),[search,setSearch]=useState(''),[status,setStatus]=useState('all'),[offset,setOffset]=useState(0);
 const [data,setData]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[reload,setReload]=useState(0);
 useEffect(()=>{
   let active=true;setLoading(true);setError('');setData(null);
   call('/v1/merchant/claims/history?offset='+offset+'&status='+status+'&q='+encodeURIComponent(search),token)
     .then(result=>{
       if(!Array.isArray(result?.rows)||!Number.isSafeInteger(result.count))throw Error(t('Could not load receipt history.'));
       if(active){if(!result.rows.length&&offset>0){setOffset(Math.max(0,offset-30));return}setData(result)}
     })
     .catch(e=>{if(active)setError(e.message)})
     .finally(()=>{if(active)setLoading(false)});
   return()=>{active=false};
 },[token,offset,status,search,reload]);
 return <div className="receipt-completed-history">
   <h2>{t('Completed receipt history')}</h2>
   <form className="row" onSubmit={e=>{e.preventDefault();setOffset(0);setSearch(query.trim())}}>
    <input aria-label={t('Search receipt history')} placeholder={t('Program, location, customer or receipt reference')} value={query} maxLength={120} onChange={e=>setQuery(e.target.value)}/>
    <select aria-label={t('Decision status')} value={status} onChange={e=>{setStatus(e.target.value);setOffset(0)}}>
      <option value="all">{t('All decisions')}</option><option value="approved">{t('Approved')}</option><option value="rejected">{t('Rejected')}</option>
    </select>
    <button type="submit" className="btn outline">{t('Search')}</button>
   </form>
   {error&&<><InlineError message={error} onDismiss={()=>setError('')}/><button type="button" className="btn outline" onClick={()=>setReload(n=>n+1)}>{t('Retry')}</button></>}
   {loading?<p role="status">{t('Loading receipt history…')}</p>:data&&<>
     {data.rows.length?data.rows.map(row=><section className="pruvs-receipt-package" key={row.claim_id}>
      <header><strong>{row.program_title||t('Loyalty program')}</strong><small>{row.location_name||''} · {row.consumer_label}</small></header>
      <div className="receipt-package-summary"><span className={'pill '+(row.status==='approved'?'good':'')}>{t(row.status==='approved'?'Approved':'Rejected')}</span><strong>{row.currency?cash(row.amount_minor,row.currency):t('Amount unavailable')}</strong></div>
      <small>{t('Submitted')}: {new Date(row.submitted_at).toLocaleDateString()}</small>
      <details><summary>{t('Receipt reference')}</summary><small style={{overflowWrap:'anywhere'}}>{row.receipt_reference}</small></details>
     </section>):<p>{t('No completed receipts match your search.')}</p>}
     <div className="row" style={{justifyContent:'space-between',flexWrap:'wrap'}}>
      <button className="btn outline" type="button" disabled={!offset} onClick={()=>setOffset(n=>Math.max(0,n-30))}>{t('Previous')}</button>
      <small>{data.count?offset+1:0}–{offset+data.rows.length} / {data.count}</small>
      <button className="btn outline" type="button" disabled={data.next_offset==null} onClick={()=>setOffset(data.next_offset)}>{t('Next')}</button>
     </div>
   </>}
 </div>;
}
