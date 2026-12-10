import React,{useEffect,useState} from 'react';
import {Gift,PencilLine,PauseCircle,PlayCircle,Check,X,ShieldCheck,Copy,Trash2,Archive,RotateCcw,MapPin,Sparkles,ExternalLink,AlertTriangle,ChevronRight} from 'lucide-react';
import ActivationPanel from './ActivationPanel.jsx';
import {useBusinessLanguage} from './i18n.jsx';
import './business-management-v073.css';
import './loyalty-management-v074.css';

const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
const statuses=['draft','published','paused','archived'];
const statusLabel={draft:'Draft',published:'Published program',paused:'Paused program',archived:'Program Archived'};

async function changeProgram(path,token,method='POST',body){
  const res=await fetch(API+path,{method,headers:{Authorization:'Bearer '+token,
    'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
  const data=await res.json().catch(()=>({}));
  if(!res.ok){
    const detail=data.detail;
    const fieldErrors=Array.isArray(detail)?detail.map(item=>{
      const field=Array.isArray(item?.loc)?item.loc.filter(x=>x!=='body').join('. '):'';
      return [field,item?.msg||item?.message].filter(Boolean).join(': ');
    }).filter(Boolean).join(' · '):'';
    const message=typeof detail==='string'?detail:
      (detail?.message||fieldErrors||data.message||
       (res.status===409?'This action conflicts with the program status, location availability, or retained history. Resolve the visible blocker and try again.':
        res.status===422?'Some program details are invalid. Review the fields and try again.':
        res.status===403?'Your account does not have permission to change this program.':
        'A server error prevented this change. Reload the page and try again. If it continues, contact support.'));
    const error=new Error(message);error.status=res.status;error.code=detail?.code;error.blockers=detail?.blockers||[];throw error;
  }
  return data;
}
function criteriaFrom(p){
  return {store_id:p.store_id,title:p.title,description:p.description||'',
    stamps_required:p.stamps_required,min_purchase_minor:p.min_purchase_minor,
    reward_minor:p.reward_minor};
}
export default function ProgramManager({programs=[],stores=[],campaigns=[],token,onRefresh,notify,onAddStore,onCreateProgram,onVerifyPurchases,canManage=true,focusProgramId='',onFocusHandled,onOpenLocation,onOpenProgram,onOpenCampaign,onOpenView}){
  const {t}=useBusinessLanguage();
  const [editing,setEditing]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState(''),[errorProgramId,setErrorProgramId]=useState(''),[blockers,setBlockers]=useState([]);
  const [draft,setDraft]=useState({});
  const [query,setQuery]=useState(''),[status,setStatus]=useState('all'),[location,setLocation]=useState('all');
  const counts=Object.fromEntries(['all',...statuses].map(key=>[key,key==='all'?programs.length:programs.filter(p=>p.status===key).length]));
  const filtered=programs.filter(p=>(status==='all'||p.status===status)&&
    (location==='all'||p.store_id===location)&&
    [p.title,p.description].join(' ').toLowerCase().includes(query.toLowerCase()));
  const canDelete=p=>['draft','archived'].includes(p.status)&&
    !(p.memberships||p.pending_claims||p.outstanding_rewards||p.purchase_codes||p.redemptions||p.campaigns);
  const editingProgram=programs.find(p=>p.id===editing);
  const editingLocation=stores.find(s=>s.id===(draft.store_id||editingProgram?.store_id));
  const editingCampaigns=campaigns.filter(c=>c.program_id===editingProgram?.id);
  useEffect(()=>{
    if(focusProgramId&&programs.some(p=>p.id===focusProgramId)){
      const target=programs.find(p=>p.id===focusProgramId);setStatus('all');setLocation('all');setQuery('');
      setEditing(target.id);setDraft(criteriaFrom(target));onFocusHandled?.();
    }
  },[focusProgramId,programs,onFocusHandled]);

  async function act(id,method,path,body,success='Program updated successfully'){
    const keepEditorOpen=editing===id;
    setBusy(id);setError('');setErrorProgramId('');setBlockers([]);
    try{
      const result=await changeProgram(path,token,method,body);
      await onRefresh?.();
      setEditing(null);setError('');setErrorProgramId('');setBlockers([]);
      notify?.(t(result.history_retained ? 'Program removed. Linked history was kept.' : success));
    }catch(e){
      setError(e.message||'Update failed');setErrorProgramId(id);setBlockers(e.blockers||[]);
    }
    finally{setBusy('')}
  }
  function open(p){setEditing(p.id);setDraft(criteriaFrom(p));setError('');setErrorProgramId('');setBlockers([])}
  async function edit(p){
    if(p.status==='draft'){open(p);return}
    setBusy(p.id);setError('');
    try{
      const copy=await changeProgram('/v1/merchant/programs/'+p.id+'/duplicate',token,'POST');
      await onRefresh?.();
      open({...copy,status:'draft'});
      notify?.(t('A new draft was created. The existing program and its customer history remain unchanged.'));
    }catch(e){setError(e.message||'Could not create a draft');setErrorProgramId(p.id);setBlockers(e.blockers||[]);}
    finally{setBusy('')}
  }
  return <>
    <ActivationPanel token={token} stores={stores} programs={programs} onAddStore={onAddStore}
      onCreateProgram={onCreateProgram}
      onViewPrograms={()=>document.getElementById('pruvs-programs-list')?.scrollIntoView({behavior:'smooth',block:'start'})}
      onVerifyPurchases={onVerifyPurchases}/>
    <section className="panel pruvs-program-management" id="pruvs-programs-list">
      <div className="panel-heading"><h2>{t('Manage loyalty programs')}</h2><span>{t('{count} total',{count:programs.length})}</span></div>
      <p className="helper">{t('Manage each program in its own card. Published criteria are protected; edit them in a new draft to preserve customer history.')}</p>
      <div className="pruvs-program-filters">
        <label>{t('Search programs')}<input type="search" value={query} onChange={e=>setQuery(e.target.value)}/></label>
        <label>{t('Location')}<select value={location} onChange={e=>setLocation(e.target.value)}>
          <option value="all">{t('All locations')}</option>{stores.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
        </select></label>
      </div>
      <div className="pruvs-management-tabs" role="tablist" aria-label={t('Filter loyalty programs by status')}>
        {['all',...statuses].map(key=><button type="button" role="tab" aria-selected={status===key}
          className={status===key?'active':''} key={key} onClick={()=>setStatus(key)}>
          {t(key==='all'?'All programs':statusLabel[key]||key)}<span>{counts[key]}</span>
        </button>)}
      </div>
      {filtered.length?<div className="pruvs-program-list">
        {filtered.map(p=><article className="pruvs-program-card" key={p.id}>
          <div className="pruvs-program-card-head">
            <span className="pruvs-program-icon"><Gift size={19}/></span>
            <div className="pruvs-program-meta"><strong>{stores.find(s=>s.id===p.store_id)?.name||t('Location not found')} · {p.title}</strong></div>
            <span className={'pill '+(p.status==='published'?'good':'')}>{t(statusLabel[p.status]||p.status)}</span>
          </div>
          <p className="pruvs-program-description">{p.description||t('No program description')}</p>
          <div className="pruvs-program-criteria">
            <div><small>{t('Required verified purchases')}</small><strong>{p.stamps_required}</strong></div>
            <div><small>{t('Minimum purchase (RON)')}</small><strong>{((p.min_purchase_minor||0)/100).toFixed(2)} {p.currency||'RON'}</strong></div>
            <div><small>{t('Reward value (RON)')}</small><strong>{(p.reward_minor/100).toFixed(2)} {p.currency||'RON'}</strong></div>
          </div>
          <div className="pruvs-program-stats">
            <span>{t('Members')}: <b>{p.memberships??0}</b></span>
            <span>{t('Pending claims')}: <b>{p.pending_claims??0}</b></span>
            <span>{t('Outstanding rewards')}: <b>{p.outstanding_rewards??0}</b></span>
            <span>{t('Campaigns')}: <b>{p.campaigns??0}</b></span>
            <span>{t('Purchase codes')}: <b>{p.purchase_codes??0}</b></span>
            <span>{t('Discount redemptions')}: <b>{p.redemptions??0}</b></span>
          </div>
          <details className="pruvs-program-tree"><summary><span><MapPin size={14}/>{t(stores.find(s=>s.id===p.store_id)?.name||'Location not found')}</span><ChevronRight size={14}/></summary>
            <div className="pruvs-program-tree-children"><span className="pruvs-program-tree-current"><Gift size={14}/>{stores.find(s=>s.id===p.store_id)?.name||t('Location not found')} · {p.title}</span>
              {campaigns.filter(c=>c.program_id===p.id).length?campaigns.filter(c=>c.program_id===p.id).map(c=><button type="button" key={c.id} onClick={()=>onOpenCampaign?.(c.id,p.id)}><Sparkles size={14}/><span>{c.headline}</span><small>{t(c.status||'draft')}</small><ExternalLink size={13}/></button>):<small>{t('No campaigns in this program')}</small>}
            </div>
          </details>
          {canManage&&<div className="pruvs-program-actions">
            <button type="button" className="btn subtle" disabled={!!busy} onClick={()=>edit(p)}>
              <PencilLine size={15}/>{t(p.status==='draft'?'Edit criteria':'Edit criteria in new draft')}
            </button>
            {p.status==='draft'&&<button type="button" className="btn primary" disabled={!!busy}
              onClick={()=>act(p.id,'POST','/v1/merchant/programs/'+p.id+'/publish')}>
              <Check size={15}/>{t('Publish')}
            </button>}
            {p.status==='published'&&<button type="button" className="btn outline" disabled={!!busy}
              onClick={()=>{if(window.confirm(t('Pause this program for new purchases?')))act(p.id,'POST','/v1/merchant/programs/'+p.id+'/pause')}}>
              <PauseCircle size={15}/>{t('Pause')}
            </button>}
            {p.status==='paused'&&<button type="button" className="btn primary" disabled={!!busy}
              onClick={()=>act(p.id,'POST','/v1/merchant/programs/'+p.id+'/resume')}>
              <PlayCircle size={15}/>{t('Resume')}
            </button>}
            <button type="button" className="btn outline" disabled={!!busy}
              onClick={()=>act(p.id,'POST','/v1/merchant/programs/'+p.id+'/duplicate')}>
              <Copy size={15}/>{t('Duplicate')}
            </button>
            {['draft','paused'].includes(p.status)&&<button type="button" className="btn outline" disabled={!!busy}
              onClick={()=>{if(window.confirm(t('Archive this program? Customer history is retained.')))act(p.id,'POST','/v1/merchant/programs/'+p.id+'/archive')}}>
              <Archive size={15}/>{t('Archive')}
            </button>}
            {p.status==='archived'&&<button type="button" className="btn outline" disabled={!!busy}
              onClick={()=>act(p.id,'POST','/v1/merchant/programs/'+p.id+'/restore')}>
              <RotateCcw size={15}/>{t('Restore')}
            </button>}
            {['draft','archived'].includes(p.status)&&<button type="button" className="btn danger" disabled={!!busy||!canDelete(p)}
              title={canDelete(p)?t('Delete program'):t('Customer or campaign history prevents permanent deletion.')}
              onClick={()=>{if(canDelete(p)&&window.confirm(t('Delete loyalty program "{name}" from your workspace? Any linked history that needs to be kept will remain on file.',{name:p.title})))act(p.id,'DELETE','/v1/merchant/programs/'+p.id,undefined,'Program deleted')}}>
              <Trash2 size={15}/>{t('Delete')}
            </button>}
          </div>}
          {error&&errorProgramId===p.id&&!editing&&<div className="pruvs-management-error" role="alert">
            <AlertTriangle size={18}/><span>{t(error)}</span>
            <button type="button" className="pruvs-management-error-dismiss" aria-label={t('Dismiss error')} onClick={()=>{setError('');setErrorProgramId('');setBlockers([])}}><X size={14}/></button>
          </div>}
          {canManage&&['draft','archived'].includes(p.status)&&!canDelete(p)&&
            <small className="pruvs-program-retain-note">{t('Customer, purchase-code, campaign, or redemption history prevents permanent deletion. Keep this program archived to preserve the record.')}</small>}
        </article>)}
      </div>:<p className="helper">{t('No programs in this status. Choose another status or create a draft.')}</p>}
    </section>
    {editingProgram&&<div className="pruvs-program-dialog-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget){setEditing(null);setError('');setBlockers([])}}}>
      <section className="pruvs-program-dialog" role="dialog" aria-modal="true" aria-labelledby="pruvs-program-dialog-title">
        <header className="pruvs-program-dialog-head"><div><span className="eyebrow">{t('Loyalty program')}</span><h2 id="pruvs-program-dialog-title">{t('Edit criteria')}</h2><p>{stores.find(s=>s.id===editingProgram.store_id)?.name||t('Location not found')} · {editingProgram.title}</p></div>
          <button type="button" className="btn outline" aria-label={t('Close program editor')} onClick={()=>{setEditing(null);setError('');setBlockers([])}}><X size={17}/></button>
        </header>
        <div className="pruvs-program-dialog-body">
          {error&&<div className="pruvs-management-error" role="alert"><AlertTriangle size={18}/><span>{t(error)}</span><button type="button" className="pruvs-management-error-dismiss" aria-label={t('Dismiss error')} onClick={()=>{setError('');setErrorProgramId('');setBlockers([])}}><X size={14}/></button></div>}
          {editingLocation&&(editingLocation.active===false||editingLocation.archived)&&<div className="pruvs-program-blocker" role="status">
            <div><AlertTriangle size={18}/><span><strong>{t('This program’s location is unavailable.')}</strong><small>{t('Activate the location before publishing or resuming this program.')}</small></span></div>
            <button type="button" className="btn subtle" onClick={()=>{const id=editingLocation.id;setEditing(null);onOpenLocation?.(id)}}>{t('Open location settings')} <ExternalLink size={14}/></button>
          </div>}
          {blockers.length>0&&<div className="pruvs-program-blocker-list">{blockers.map((item,i)=><article key={item.program_id||item.type+i}><span><strong>{t(item.title||item.message||item.type)}</strong>{item.count>0&&<small>{t('{count} records need review',{count:item.count})}</small>}</span>
            <button type="button" className="btn subtle" onClick={()=>{setEditing(null);if(item.view==='loyalty'&&item.program_id)onOpenProgram?.(item.program_id);else if(item.store_id||item.location_id||item.type==='location')onOpenLocation?.(item.store_id||item.location_id||editingProgram.store_id);else onOpenView?.(item.view||'loyalty',item.program_id,item.campaign_id)}}>{t(item.view==='claims'?'Open purchase reviews':item.view==='integrations'?'Open rewards':item.view==='loyalty'?'Open program':'Open location')} <ExternalLink size={13}/></button></article>)}</div>}
          <form className="pruvs-program-editor" onSubmit={e=>{
            e.preventDefault();
            const original=criteriaFrom(editingProgram);
            const changes=Object.fromEntries(Object.entries(draft).filter(([key,value])=>value!==original[key]));
            if(!Object.keys(changes).length){setError('No changes to save.');setErrorProgramId(editingProgram.id);return;}
            act(editingProgram.id,'PATCH','/v1/merchant/programs/'+editingProgram.id,changes);
          }}>
            <label>{t('Location')}<select required value={draft.store_id||''} onChange={e=>setDraft(x=>({...x,store_id:e.target.value}))}>
              {stores.filter(s=>s.active!==false||s.id===draft.store_id).map(s=><option value={s.id} key={s.id}>{s.name}{s.active===false?' · '+t('Inactive'):''}</option>)}
            </select></label>
            <label>{t('Name')}<input required minLength={3} maxLength={180} value={draft.title||''} onChange={e=>setDraft(x=>({...x,title:e.target.value}))}/></label>
            <label>{t('Program description')}<textarea value={draft.description||''} maxLength={500} onChange={e=>setDraft(x=>({...x,description:e.target.value}))}/></label>
            <div className="pruvs-program-editor-grid">
              <label>{t('Required verified purchases')}<input type="number" min={2} max={30} required value={draft.stamps_required??''} onChange={e=>setDraft(x=>({...x,stamps_required:Number(e.target.value)}))}/></label>
              <label>{t('Minimum purchase (RON)')}<input type="number" min={0} step={0.01} required value={draft.min_purchase_minor==null?'':draft.min_purchase_minor/100} onChange={e=>setDraft(x=>({...x,min_purchase_minor:Math.round(Number(e.target.value)*100)}))}/></label>
              <label>{t('Reward value (RON)')}<input type="number" min={0.01} step={0.01} required value={draft.reward_minor==null?'':draft.reward_minor/100} onChange={e=>setDraft(x=>({...x,reward_minor:Math.round(Number(e.target.value)*100)}))}/></label>
            </div>
            <p className="helper"><ShieldCheck size={13}/>{t('Published criteria are protected. Editing a published program creates a new draft and preserves its customer history.')}</p>
            {editingCampaigns.length>0&&<div className="pruvs-program-dialog-campaigns"><strong>{t('Campaigns linked to this program')}</strong>{editingCampaigns.map(c=><button key={c.id} type="button" onClick={()=>{setEditing(null);onOpenCampaign?.(c.id,editingProgram.id)}}><Sparkles size={14}/>{c.headline}<ExternalLink size={13}/></button>)}</div>}
            <div className="pruvs-program-actions"><button type="button" className="btn outline" onClick={()=>{setEditing(null);setError('');setBlockers([])}}><X size={15}/>{t('Cancel')}</button>
              {canManage&&editingProgram.status==='published'&&<button type="button" className="btn outline" disabled={!!busy} onClick={()=>{if(window.confirm(t('Pause this program for new purchases?')))act(editingProgram.id,'POST','/v1/merchant/programs/'+editingProgram.id+'/pause',undefined,'Program paused')}}><PauseCircle size={15}/>{t('Pause program')}</button>}
              {canManage&&['draft','paused'].includes(editingProgram.status)&&<button type="button" className="btn outline" disabled={!!busy} onClick={()=>act(editingProgram.id,'POST','/v1/merchant/programs/'+editingProgram.id+'/archive',undefined,'Program archived')}><Archive size={15}/>{t('Archive program')}</button>}
              {canManage&&['draft','archived'].includes(editingProgram.status)&&<button type="button" className="btn danger" disabled={!!busy||!canDelete(editingProgram)} title={canDelete(editingProgram)?t('Delete program'):t('Customer or campaign history prevents permanent deletion.')} onClick={()=>{if(canDelete(editingProgram)&&window.confirm(t('Delete loyalty program "{name}" from your workspace? Any linked history that needs to be kept will remain on file.',{name:editingProgram.title})))act(editingProgram.id,'DELETE','/v1/merchant/programs/'+editingProgram.id,undefined,'Program deleted')}}><Trash2 size={15}/>{t('Delete')}</button>}
              <button className="btn primary" disabled={!!busy}><Check size={15}/>{t('Save changes')}</button></div>
          </form>
        </div>
      </section>
    </div>}
  </>;
}
