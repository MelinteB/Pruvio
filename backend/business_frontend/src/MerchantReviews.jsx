import React,{useEffect,useState} from 'react';
import {CheckCircle2,AlertTriangle,RefreshCw,ShieldCheck} from 'lucide-react';
import {useBusinessLanguage} from './i18n.jsx';

const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
async function call(path,token,method='GET',body){
 const res=await fetch(API+path,{method,cache:'no-store',headers:{
  Authorization:'Bearer '+token,Accept:'application/json',
  ...(body===undefined?{}:{'Content-Type':'application/json'})
 },...(body===undefined?{}:{body:JSON.stringify(body)})});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:(data.detail?.message||'Review request failed'));
 return data;
}

export default function MerchantReviews({token}){
 const {t}=useBusinessLanguage();
 const [rows,setRows]=useState([]),[status,setStatus]=useState('pending_review');
 const [loading,setLoading]=useState(false),[busy,setBusy]=useState(false);
 const [notes,setNotes]=useState({}),[checked,setChecked]=useState({});
 const [error,setError]=useState(''),[message,setMessage]=useState('');
 async function refresh(next=status){
  setLoading(true);
  try{
   const data=await call('/v1/platform/merchant-reviews?status='+encodeURIComponent(next),token);
   setRows(Array.isArray(data)?data:[]);setError('');
  }catch(ex){setError(ex.message)}
  finally{setLoading(false)}
 }
 useEffect(()=>{if(token)refresh(status)},[token,status]);
 async function decide(row,action){
  if(action==='approve'&&!checked[row.signup_id])return;
  const note=(notes[row.signup_id]||'').trim();
  if(action==='reject'&&!note){setError(t('Provide a reason for rejection.'));return}
  if(!window.confirm(t(action==='approve'?'Approve this merchant account?':'Reject this merchant application?')))return;
  setBusy(true);setError('');setMessage('');
  try{
   await call('/v1/platform/merchant-reviews/'+encodeURIComponent(row.signup_id)+'/decision',token,'POST',{action,note});
   setMessage(t('Decision recorded.'));await refresh();
  }catch(ex){setError(ex.message)}
  finally{setBusy(false)}
 }
 return <section className="panel" aria-label={t('Merchant account reviews')}>
  <div className="panel-heading"><h2><ShieldCheck size={20}/>{t('Merchant account reviews')}</h2></div>
  <p className="helper">{t('Verify the legal details before approving. Approval activates the verified owner account.')}</p>
  <div className="pruvs-admin-filters" role="group" aria-label={t('Review status')}>
   {[
     ['pending_review','Pending'],['approved','Approved'],['rejected','Rejected']
   ].map(([value,label])=><button type="button" key={value}
    className={'btn '+(status===value?'primary':'outline')} aria-pressed={status===value}
    disabled={busy} onClick={()=>setStatus(value)}>{t(label)}</button>)}
   <button type="button" className="btn subtle" disabled={loading||busy} onClick={()=>refresh()}><RefreshCw size={16}/>{t('Refresh')}</button>
  </div>
  {error&&<p role="alert" className="promo-error"><AlertTriangle size={16}/>{t(error)}</p>}
  {message&&<p role="status" className="promo-notice"><CheckCircle2 size={16}/>{message}</p>}
  {loading?<p className="helper">{t('Loading merchant applications…')}</p>:
   rows.length===0?<p className="helper">{t('No merchant applications in this status.')}</p>:
   rows.map(row=><article key={row.signup_id} className="list-row">
    <div className="row-main">
     <strong>{row.details?.legal_name||row.merchant_name}</strong>
     <small>{row.details?.trade_name} · {row.details?.city}, {row.details?.county}</small>
     <small>{t('Tax ID')}: {row.details?.tax_id||'—'} · {t('Registry number')}: {row.details?.registry_number||'—'} · CAEN {row.details?.caen_code||'—'}</small>
     <small>{t('Address')}: {row.details?.registered_address||'—'}, {row.details?.postal_code||'—'} {row.details?.country||''}</small>
     <small>{t('Owner')}: {row.details?.owner_full_name||'—'} · {row.details?.owner_email||'—'}</small>
     <small>{t('Business contact')}: {row.details?.business_email||'—'} · {row.details?.business_phone||'—'}</small>
     <small>{t('Email verified')}: {row.email_verified?t('Yes'):t('No')} · {t('Terms version')}: {row.details?.terms_version||'—'} · {t('Privacy version')}: {row.details?.privacy_version||'—'}</small>
     <small>{t('Application status')}: {row.status}</small>
     {row.status==='pending_review'&&<>
      <label>{t('Decision note')}<input maxLength={500} value={notes[row.signup_id]||''}
       onChange={e=>setNotes(previous=>({...previous,[row.signup_id]:e.target.value}))}
       placeholder={t('Required when rejecting')}/></label>
      <label><input type="checkbox" checked={!!checked[row.signup_id]}
       onChange={e=>setChecked(previous=>({...previous,[row.signup_id]:e.target.checked}))}/>
       {t('I reviewed the legal details and verified email.')}</label>
     </>}
    </div>
    {row.status==='pending_review'&&<div className="row wrap">
     <button type="button" className="btn primary" disabled={busy||!row.email_verified||!checked[row.signup_id]}
      onClick={()=>decide(row,'approve')}>{t('Approve merchant')}</button>
     <button type="button" className="btn outline" disabled={busy||!(notes[row.signup_id]||'').trim()}
      onClick={()=>decide(row,'reject')}>{t('Reject application')}</button>
    </div>}
   </article>)}
 </section>
}
