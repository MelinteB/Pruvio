import React,{useEffect,useMemo,useState} from 'react';
import {Bot,CheckCircle2,RefreshCw,Save,Search,ShieldCheck} from 'lucide-react';

const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
async function request(path,token,method='GET',body){
  const response=await fetch(API+path,{method,cache:'no-store',headers:{Authorization:'Bearer '+token,Accept:'application/json',...(body===undefined?{}:{'Content-Type':'application/json'})},...(body===undefined?{}:{body:JSON.stringify(body)})});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:(data.detail?.message||`Request failed (${response.status})`));
  return data;
}

export default function CampaignAiScripts({token}){
  const [rows,setRows]=useState([]),[drafts,setDrafts]=useState({}),[query,setQuery]=useState('');
  const [loading,setLoading]=useState(true),[saving,setSaving]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
  async function refresh(){setLoading(true);setError('');try{const data=await request('/v1/platform/campaign-ai-profiles',token);setRows(data);setDrafts(Object.fromEntries(data.map(row=>[row.staff_id,row.script||''])));}catch(e){setError(e.message);}finally{setLoading(false);}}
  useEffect(()=>{if(token)refresh();},[token]);
  const visible=useMemo(()=>rows.filter(row=>`${row.email} ${row.merchant_name}`.toLowerCase().includes(query.toLowerCase())),[rows,query]);
  async function save(row){setSaving(row.staff_id);setError('');setNotice('');try{await request('/v1/platform/campaign-ai-profiles/'+encodeURIComponent(row.staff_id),token,'PUT',{script:drafts[row.staff_id]||''});setNotice(`Saved campaign AI script for ${row.email}.`);await refresh();}catch(e){setError(e.message);}finally{setSaving('');}}
  return <section className="pruvs-admin-ai-scripts">
    <div className="pruvs-admin-ai-intro"><span><Bot size={19}/></span><div><h2>Campaign AI scripts</h2><p>Each merchant user has a private creative profile. Their saved copy edits help tune future drafts for that user only.</p></div><button className="btn outline" type="button" disabled={loading||!!saving} onClick={refresh}><RefreshCw size={15}/> Refresh</button></div>
    <div className="pruvs-admin-ai-guard"><ShieldCheck size={17}/><span>Scripts guide tone, visual storytelling and captions. Published location and loyalty terms remain locked and authoritative.</span></div>
    {error&&<p className="promo-error" role="alert">{error}</p>}{notice&&<p className="promo-notice" role="status"><CheckCircle2 size={16}/>{notice}</p>}
    <label className="pruvs-admin-ai-search"><Search size={16}/><input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search merchant users or businesses"/></label>
    {loading?<p className="helper">Loading campaign users…</p>:visible.length?visible.map(row=><article className="pruvs-admin-ai-card" key={row.staff_id}>
      <header><div><strong>{row.merchant_name}</strong><small>{row.email} · {row.role}{row.active?'':' · inactive'}</small></div><span className={row.customized?'is-custom':'is-default'}>{row.customized?'Custom script':'Professional default'}</span></header>
      <label>Per-user campaign script<textarea rows={6} maxLength={4000} value={drafts[row.staff_id]||''} onChange={e=>setDrafts(previous=>({...previous,[row.staff_id]:e.target.value}))} placeholder="Leave blank to use the Pruvs professional default script."/><small>{(drafts[row.staff_id]||'').length}/4000 characters · Includes location and published loyalty details automatically.</small></label>
      <button className="btn primary" type="button" disabled={!!saving} onClick={()=>save(row)}><Save size={15}/>{saving===row.staff_id?'Saving…':'Save script'}</button>
    </article>):<p className="helper">No merchant users match this search.</p>}
  </section>;
}
