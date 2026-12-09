import React,{useEffect,useRef,useState} from 'react';
import {ExternalLink,MapPin,Search,Star,Navigation,Link2,Link2Off,Save,Trash2,Gift,Sparkles,X,AlertCircle} from 'lucide-react';
import './business-management-v073.css';
import {useBusinessLanguage} from './i18n.jsx';
import InlineError from './InlineError.jsx';
import {merchantPlacesRequest,useMerchantPlaces} from './merchantPlaces.js';
import './location-manager-v0618.css';
import './loyalty-management-v074.css';

const embedKey=(import.meta.env.VITE_GOOGLE_MAPS_EMBED_KEY||'').trim();
function Rating({place}){
  const {t}=useBusinessLanguage();
  return <div className="pruvs-location-google-review">
    <div className="pruvs-location-google-stars"><Star size={16} fill="currentColor"/>
      <strong>{place.rating!=null?Number(place.rating).toFixed(1):t('No rating')}</strong>
      {place.user_rating_count!=null&&<small>{t('Google reviews: {count}',{count:place.user_rating_count})}</small>}
      {place.maps_url&&<a href={place.maps_url} target="_blank" rel="noopener noreferrer">Google Maps <ExternalLink size={13}/></a>}
    </div>
    {place.reviews?.length>0&&<div className="pruvs-location-review-list">{place.reviews.slice(0,3).map((review,i)=><blockquote key={i}>
      <span><Star size={13} fill="currentColor"/> {review.rating} · {review.author_url?
        <a href={review.author_url} target="_blank" rel="noopener noreferrer">{review.author_name||t('Google reviewer')}</a>:
        (review.author_name||t('Google reviewer'))}</span>
      <p>{review.text||t('Review published on Google Maps')}</p>
    </blockquote>)}</div>}
    <small>{t('Reviews and ratings are provided live by Google Maps.')}</small>
  </div>;
}
export default function LocationManager({stores=[],programs=[],campaigns=[],token,canManage=true,onChange,onNotice,focusLocationId='',onFocusHandled,onOpenProgram,onOpenView}){
  const {t,language}=useBusinessLanguage();
  const [selected,setSelected]=useState(stores[0]?.id||'');
  const [dialogId,setDialogId]=useState('');
  const [blocker,setBlocker]=useState(null);
  const [filter,setFilter]=useState('all'),[search,setSearch]=useState('');
  const [place,setPlace]=useState(null),[detailsFailed,setDetailsFailed]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const filtered=stores.filter(s=>(filter==='all'||(filter==='active'?s.active!==false:filter==='inactive'?s.active===false&&!s.archived:filter==='archived'?s.archived:!!s.google_place_id))&&[s.name,s.address].join(' ').toLowerCase().includes(search.toLowerCase()));
  const store=stores.find(s=>s.id===dialogId);
  const storePrograms=store?programs.filter(p=>p.store_id===store.id):[];
  const canDeleteLocation=Boolean(store?.archived);
  const [draft,setDraft]=useState(null);
  const errorRef=useRef(null);
  const google=useMerchantPlaces(token,language,canManage);
  const canFetchDetails=!canManage||google.readiness?.places_search_enabled===true||google.readiness?.unreachable===true;
  useEffect(()=>{
    if(focusLocationId&&stores.some(s=>s.id===focusLocationId)){
      setSelected(focusLocationId);setDialogId(focusLocationId);onFocusHandled?.();
    }
  },[focusLocationId,stores,onFocusHandled]);
  useEffect(()=>{
    setPlace(null);
    setDetailsFailed(false);
    if(!store?.google_place_id||!canFetchDetails)return;
    const controller=new AbortController();
    const path='/v1/merchant/places/'+encodeURIComponent(store.google_place_id)+'?'+new URLSearchParams({language});
    merchantPlacesRequest(path,token,{signal:controller.signal})
      .then(data=>{if(!controller.signal.aborted)setPlace(data)})
      .catch(()=>{if(!controller.signal.aborted)setDetailsFailed(true)});
    return()=>controller.abort();
  },[store?.id,store?.google_place_id,token,language,canFetchDetails]);
  useEffect(()=>{if(store)setDraft({name:store.name,address:store.address||'',latitude:store.latitude,longitude:store.longitude,active:store.active!==false});},[store?.id,store?.name,store?.address,store?.latitude,store?.longitude,store?.active]);
  useEffect(()=>{if(error)errorRef.current?.scrollIntoView?.({behavior:'smooth',block:'nearest'});},[error]);

  async function lifecycle(action){
    if(!store||!window.confirm(t(action==='archive'?'Archive this location? Existing records will remain.':'Restore this location as inactive?')))return;
    setBusy(true);setError('');
    try{await merchantPlacesRequest('/v1/merchant/stores/'+encodeURIComponent(store.id)+'/'+action,token,{method:'POST'});onNotice?.(t('Location updated.'));await onChange?.();}
    catch(ex){setError(ex.message);setBlocker({action:'archive',message:ex.message,steps:ex.blockers?.length?ex.blockers:storePrograms.filter(p=>p.status==='published').map(p=>({type:'program',view:'loyalty',program_id:p.id,title:p.title,status:p.status,count:1}))})}finally{setBusy(false)}
  }
  async function deleteLocation(){
    if(!store||!canDeleteLocation)return;
    if(!window.confirm(t('Delete location "{name}" permanently? It can only be deleted when it has no loyalty programs.',{name:store.name})))return;
    setBusy(true);setError('');
    try{
      await merchantPlacesRequest('/v1/merchant/stores/'+encodeURIComponent(store.id),token,{method:'DELETE'});
      setPlace(null);onNotice?.(t('Location deleted.'));setSelected('');await onChange?.();
    }catch(ex){setError(ex.message||t('Could not delete this location.'));setBlocker({action:'delete',message:ex.message||t('Could not delete this location.'),steps:ex.blockers?.length?ex.blockers:storePrograms.map(p=>({type:'program',view:'loyalty',program_id:p.id,title:p.title,status:p.status,campaigns:campaigns.filter(c=>c.program_id===p.id).length,count:1}))})}finally{setBusy(false)}
  }

  async function saveLocation(event){
    event.preventDefault();setBusy(true);setError('');
    try{
      await merchantPlacesRequest('/v1/merchant/stores/'+encodeURIComponent(store.id),token,{method:'PUT',body:{...draft,latitude:Number(draft.latitude),longitude:Number(draft.longitude)}});
      onNotice?.(t('Location updated.'));await onChange?.();
    }catch(ex){setError(ex.message||t('Could not update this location.'));}finally{setBusy(false)}
  }

  async function link(placeId){
    if(!window.confirm(t('Connect this Google Maps listing to {name}?',{name:store.name})))return;
    setBusy(true);setError('');
    try{
      const data=await merchantPlacesRequest('/v1/merchant/stores/'+encodeURIComponent(store.id)+'/google-place',token,{method:'POST',body:{place_id:placeId}});
      setPlace(data.place);google.changeQuery('');onNotice?.(t('Google Maps location connected.'));await onChange?.();
    }catch{setError('Could not connect the Google Maps listing. Try again.')}finally{setBusy(false)}
  }
  async function unlink(){
    if(!window.confirm(t('Disconnect this Google Maps listing? Your Pruvs location will remain available.')))return;
    setBusy(true);setError('');
    try{
      await merchantPlacesRequest('/v1/merchant/stores/'+encodeURIComponent(store.id)+'/google-place',token,{method:'DELETE'});
      setPlace(null);onNotice?.(t('Google Maps link disconnected.'));await onChange?.();
    }catch{setError('Could not disconnect the Google Maps listing. Try again.')}finally{setBusy(false)}
  }
  return <section className="panel pruvs-location-manager pruvs-location-management" aria-label={t('Location management')}>
    <div className="panel-heading"><h2><MapPin size={21}/> {t('Location management')}</h2><span>{t('{count} total locations',{count:stores.length})}</span></div>
    <p>{t('Connect a Google Maps listing so customers can view live ratings and get directions.')}</p>
    <div className="pruvs-location-filters"><label>{t('Search locations')}<input type="search" value={search} onChange={e=>setSearch(e.target.value)}/></label></div>
    <div className="pruvs-management-tabs" role="tablist" aria-label={t('Filter locations by status')}>
      {['all','active','inactive','archived','linked'].map(key=>{
        const n=stores.filter(s=>(key==='all'||(key==='active'?s.active!==false:key==='inactive'?s.active===false&&!s.archived:key==='archived'?s.archived:!!s.google_place_id))&&[s.name,s.address].join(' ').toLowerCase().includes(search.toLowerCase())).length;
        return <button type="button" role="tab" aria-selected={filter===key} className={filter===key?'active':''} key={key} onClick={()=>setFilter(key)}>{t(key)}<span>{n}</span></button>;
      })}
    </div>
    <div className="pruvs-location-card-grid" role="list" aria-label={t('Select a location to manage')}>
      {filtered.map(s=><button type="button" key={s.id}
        className={'pruvs-location-card'+(selected===s.id?' selected':'')} aria-pressed={selected===s.id}
        onClick={()=>{setSelected(s.id);setDialogId(s.id);setBlocker(null);google.changeQuery('');setError('');}}>
        <span className="pruvs-location-card-head"><strong>{s.name}</strong><span className={'pill '+(s.archived?'':'good')}>{t(s.archived?'archived':s.active===false?'inactive':'active')}</span></span>
        <small>{s.address||t('Address not specified')}</small>
        <small>{t('{programs} programs · {campaigns} campaigns',{programs:s.programs??programs.filter(p=>p.store_id===s.id).length,campaigns:s.campaigns??0})}</small>
        <small>{t('{pending} pending claims · {rewards} outstanding rewards',{pending:s.pending_claims??0,rewards:s.outstanding_rewards??0})}</small>
        <span className="pruvs-location-open-label">{t('Open location details')} <ExternalLink size={13}/></span>
      </button>)}
    </div>
    {!filtered.length&&<p>{t('No matching locations')}</p>}
    {store&&<div className="pruvs-location-dialog-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget){setDialogId('');setBlocker(null)}}}>
      <section className="pruvs-location-dialog" role="dialog" aria-modal="true" aria-labelledby="pruvs-location-dialog-title">
      <header className="pruvs-location-dialog-head"><div><span className="eyebrow">{t('Location workspace')}</span><h2 id="pruvs-location-dialog-title">{store.name}</h2><p>{store.address||t('Address not specified')}</p></div>
        <button className="btn outline" type="button" aria-label={t('Close location details')} onClick={()=>{setDialogId('');setBlocker(null)}}><X size={18}/></button>
      </header>
      <div className="pruvs-location-dialog-body">
    {error&&<InlineError ref={errorRef} className="pruvs-management-error" message={t(error)} onDismiss={()=>{setError('');setBlocker(null)}}/>}
    <p>{t('Linked loyalty programs')}: {programs.filter(p=>p.store_id===store.id).length} · {t('Published')}: {programs.filter(p=>p.store_id===store.id&&p.status==='published').length}</p>
    <p>{t('Campaigns')}: {store.campaigns??0} · {t('Pending claims')}: {store.pending_claims??0} · {t('Outstanding rewards')}: {store.outstanding_rewards??0}</p>
    <section className="pruvs-location-tree" aria-label={t('Location loyalty hierarchy')}>
      <div className="pruvs-location-tree-heading"><strong>{t('Location hierarchy')}</strong><small>{t('Location → loyalty program → campaign')}</small></div>
      <div className="pruvs-location-tree-root"><MapPin size={16}/><b>{store.name}</b><span className={'pill '+(store.active===false?'':'good')}>{t(store.archived?'archived':store.active===false?'inactive':'active')}</span></div>
      {storePrograms.length?storePrograms.map(p=><div className="pruvs-location-tree-program" key={p.id}>
        <button type="button" className="pruvs-location-tree-link" onClick={()=>onOpenProgram?.(p.id)}><Gift size={16}/><span><b>{p.title}</b><small>{t('Loyalty program')} · {t(p.status||'draft')}</small></span><ExternalLink size={14}/></button>
        {campaigns.filter(c=>c.program_id===p.id).length?<div className="pruvs-location-tree-campaigns">{campaigns.filter(c=>c.program_id===p.id).map(c=><button type="button" key={c.id} onClick={()=>onOpenView?.('promotions',p.id,c.id)}><Sparkles size={14}/><span>{c.headline}</span><small>{t(c.status||'draft')}</small></button>)}</div>:<small className="pruvs-location-tree-empty">{t('No campaigns in this program')}</small>}
      </div>):<p className="pruvs-location-tree-empty">{t('No loyalty programs linked to this location')}</p>}
    </section>
    {canManage&&<div className="pruvs-location-record-actions">
      <button type="button" className="btn outline" disabled={busy} onClick={()=>lifecycle(store.archived?'restore':'archive')}>{t(store.archived?'Restore location':'Archive location')}</button>
      {store.archived&&<button type="button" className="btn danger" disabled={busy||!canDeleteLocation}
        title={canDeleteLocation?t('Review blockers for permanent deletion'):t('Archive the location before deleting it.')}
        onClick={deleteLocation}><Trash2 size={15}/>{t('Delete location')}</button>}
    </div>}
    {canManage&&store.archived&&storePrograms.length>0&&<small className="pruvs-program-retain-note">{t('Permanent deletion is blocked while programs or customer history remain. Open a program above to review its campaigns and records.')}</small>}
    {canManage&&!store.archived&&draft&&<form className="pruvs-location-edit" onSubmit={saveLocation}>
      <label>{t('Location name')}<input required minLength="2" maxLength="180" value={draft.name} onChange={e=>setDraft({...draft,name:e.target.value})}/></label>
      <label>{t('Address')}<input maxLength="250" value={draft.address} onChange={e=>setDraft({...draft,address:e.target.value})}/></label>
      <label>{t('Latitude')}<input required type="number" min="-90" max="90" step="any" value={draft.latitude} onChange={e=>setDraft({...draft,latitude:e.target.value})}/></label>
      <label>{t('Longitude')}<input required type="number" min="-180" max="180" step="any" value={draft.longitude} onChange={e=>setDraft({...draft,longitude:e.target.value})}/></label>
      <label className="pruvs-location-active"><input type="checkbox" checked={draft.active} onChange={e=>setDraft({...draft,active:e.target.checked})}/> {t('Location active')}</label>
      <button className="btn primary" disabled={busy} type="submit"><Save size={16}/> {t('Save location')}</button>
    </form>}
    {canManage&&google.canLink&&<div className="pruvs-location-search">
      <input type="search" value={google.query} minLength={3} maxLength={120} placeholder={t('Search for your business on Google Maps')}
        aria-label={t('Search location name')} onChange={e=>google.changeQuery(e.target.value)}
        onKeyDown={e=>{if(e.key==='Enter'&&!busy){e.preventDefault();google.search();}}}/>
      <button type="button" className="btn outline" disabled={busy||google.status==='searching'||google.query.trim().length<3} onClick={google.search}><Search size={17}/> {t(google.status==='searching'?'Searching…':'Search')}</button>
    </div>}
    {canManage&&!google.readiness&&<p role="status">{t('Checking Google Maps availability…')}</p>}
    {canManage&&google.unavailable&&<p role="status">{t(google.unavailable)} {t('You can use your Pruvs location without a listing.')}</p>}
    {canManage&&google.readiness?.unreachable&&<p role="status">{t('Google Maps availability could not be checked.')}
      {' '}<button type="button" className="btn subtle" onClick={google.retryReadiness}>{t('Retry')}</button></p>}
    {google.status==='error'&&<InlineError className="promo-error" message={t('Google Maps could not complete the search right now. Check your connection and try again.')}/>}
    {google.status==='empty'&&<p role="status">{t('No Google Maps listings found. Try a different search.')}</p>}
    {google.places.length>0&&<div className="pruvs-location-results" aria-label={t('Google Maps search results')}>{google.places.map(place=><div key={place.place_id}>
      <span><strong>{place.name}</strong><small>{place.address}</small><small>{t('Provided by Google Maps')}</small></span>
      <button className="btn primary" disabled={busy} type="button" onClick={()=>link(place.place_id)}><Link2 size={16}/> {t('Connect')}</button>
    </div>)}</div>}
    {store.google_place_id&&<div className="pruvs-location-linked">
      <div className="pruvs-location-actions">
        <strong>{t('Connected Google Maps listing')}</strong>
        {canManage&&<button type="button" className="btn outline" disabled={busy} onClick={unlink}><Link2Off size={15}/> {t('Disconnect')}</button>}
      </div>
      <strong>{place?.name||store.name}</strong><small>{place?.address||store.address}</small>
      {place&&<Rating place={place}/>}
      {place?.opening_hours?.length>0&&<div><strong>{t('Opening hours')}</strong><ul>{place.opening_hours.map((h,i)=><li key={i}>{h}</li>)}</ul><small>{t('Provided by Google Maps')}</small></div>}
      {detailsFailed&&<p role="status">{t('Live Google Maps details are temporarily unavailable. You can still open the listing.')}</p>}
      <div className="pruvs-location-directions">
        <a href={place?.maps_url||'https://www.google.com/maps/search/?api=1&query_place_id='+encodeURIComponent(store.google_place_id)+'&query='+encodeURIComponent(store.name)}
          target="_blank" rel="noopener noreferrer"><Navigation size={17}/> Google Maps</a>
        <a href={'https://maps.apple.com/?daddr='+encodeURIComponent(store.latitude+','+store.longitude)} target="_blank" rel="noopener noreferrer">Apple Maps</a>
        <a href={'https://waze.com/ul?ll='+encodeURIComponent(store.latitude+','+store.longitude)+'&navigate=yes'} target="_blank" rel="noopener noreferrer">Waze</a>
      </div>
      {embedKey&&<iframe title={'Google Maps '+store.name} loading="lazy" className="pruvs-location-map"
        referrerPolicy="strict-origin-when-cross-origin"
        src={'https://www.google.com/maps/embed/v1/place?key='+encodeURIComponent(embedKey)+'&q=place_id:'+encodeURIComponent(store.google_place_id)}/>}
    </div>}
    {!store.google_place_id&&!google.unavailable&&<p className="muted">{t('No Google Maps listing is connected to this location.')}</p>}
    <small>{t('Only the Google Place ID is saved when you connect a listing.')}</small>
      </div>
      {blocker&&<div className="pruvs-blocker-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setBlocker(null)}}>
        <section className="pruvs-blocker-dialog" role="dialog" aria-modal="true" aria-labelledby="pruvs-blocker-title">
          <header><div><span className="eyebrow">{t('Action needs attention')}</span><h3 id="pruvs-blocker-title">{t(blocker.action==='delete'?'Location cannot be deleted yet':'Location cannot be archived yet')}</h3></div>
            <button type="button" className="btn outline" aria-label={t('Close blockers')} onClick={()=>setBlocker(null)}><X size={17}/></button></header>
          <p>{t(blocker.message||'Resolve the items below, then retry this action.')}</p>
          <div className="pruvs-blocker-steps">{blocker.steps?.length?blocker.steps.map((step,i)=><article key={step.program_id||step.type+i}>
            <span className="pruvs-blocker-step-number">{i+1}</span><div><strong>{step.title||t(step.type)}</strong>
              <small>{step.status&&t('Status: {status}',{status:t(step.status)})}{step.count>1&&t(' · {count} records',{count:step.count})}{step.campaigns>0&&t(' · {count} campaigns',{count:step.campaigns})}{step.pending_claims>0&&t(' · {count} pending receipts',{count:step.pending_claims})}{step.outstanding_rewards>0&&t(' · {count} outstanding rewards',{count:step.outstanding_rewards})}</small></div>
            <button type="button" className="btn subtle" onClick={()=>{setBlocker(null);setDialogId('');if(step.view==='loyalty'&&step.program_id)onOpenProgram?.(step.program_id);else onOpenView?.(step.view||'loyalty',step.program_id,step.campaign_id,step.location_id||step.store_id)}}>{t(step.view==='loyalty'&&step.program_id?'Open program':'Resolve now')} <ExternalLink size={14}/></button>
          </article>):<p>{t('Review the location hierarchy and resolve its linked records before retrying.')}</p>}</div>
          <footer><button type="button" className="btn outline" onClick={()=>setBlocker(null)}>{t('Close')}</button></footer>
        </section>
      </div>}
      </section>
    </div>}
  </section>;
}
