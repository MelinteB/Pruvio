import {ScanArt} from './Pocket';
import { t,getLanguage } from "./i18n";
import React, { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowUpRight, ScanLine, ReceiptText, Users, UploadCloud, RotateCw, ChevronDown, CalendarDays, UserRoundPlus, Camera, Minus, Plus, Wallet, FolderKanban, Coins, PencilLine, Archive, Trash2, ExternalLink } from 'lucide-react';
import { request, send, uploadFile, money } from './api';
import { useApp, useLoad, Title, Panel, Spinner, Message, Field, Badge, Empty } from './common';
import CropEditor, {cropToImagePixels} from './CropEditor';
import { ReceiptPaper } from './ReceiptPaper';
import { HomeWelcome, ProcessingStatus } from './professional/BrandExperience';
import { CaptureGuide, ReceiptReviewGuide } from './professional/CorePages';
import InviteDialog from './professional/InviteDialog';
import {saveLocalReceipt,deleteLocalReceipt,downloadLocalReceipt,getLocalReceipt} from './localReceipts';
const CORE_V7140 = import.meta.env.VITE_PRUVS_CORE_V7140_ENABLED === 'true';
const CORE_PROJECTS_ENABLED = import.meta.env.VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED === 'true';
export function groupHistory(data){
  const grouped=new Map();
  for(const r of data?.receipts||[])grouped.set(r.case_id,{receipt:r,bills:[]});
  for(const b of data?.bills||[]){if(!grouped.has(b.case_id))grouped.set(b.case_id,{receipt:null,bills:[]});grouped.get(b.case_id).bills.push(b)}
  return (data?.group_order||[...grouped.keys()]).map(id=>({id,...grouped.get(id)})).filter(g=>g.receipt||g.bills?.length);
}
/** Groups visible receipts by normalized merchant; each receipt retains its own split children. */
export function groupMerchants(data) {
  const groups=new Map();
  for (const entry of groupHistory(data)) {
    const receipt=entry.receipt;
    const raw=receipt?.merchant_name && receipt.merchant_name!=='Receipt'
      ? receipt.merchant_name : entry.bills?.[0]?.source_name || receipt?.original_filename || 'Receipt';
    const name=String(raw||'Receipt').trim();
    const key=name.replace(/\s+/g,' ').toLocaleLowerCase();
    const date=receipt?.scan_date || receipt?.created_at || receipt?.date || entry.bills?.[0]?.scan_date || entry.bills?.[0]?.created_at || '';
    const item={...entry,merchantName:name,date};
    if (!groups.has(key)) groups.set(key,{key,name,receipts:[],date:''});
    const group=groups.get(key);
    group.receipts.push(item);
    if (String(date)>String(group.date)) group.date=String(date);
  }
  return [...groups.values()].map(group=>({
    ...group,receipts:group.receipts.sort((a,b)=>String(b.date).localeCompare(String(a.date)))
  })).sort((a,b)=>String(b.date).localeCompare(String(a.date)) || a.name.localeCompare(b.name));
}
const historyDate=(date)=>{
  if(!date)return t('Scan date unavailable');
  const d=new Date(date);
  return Number.isNaN(d.getTime())?t('Scan date unavailable'):new Intl.DateTimeFormat(getLanguage()==='ro'?'ro-RO':'en-GB',{year:'numeric',month:'short',day:'numeric'}).format(d);
};
function WalletLink(){
  const {data}=useLoad(()=>request('/loyalty/wallet'),[]);
  const ready=data?.rewards?.filter(r=>r.status==='available'||(r.status==='reserved'&&Date.parse(r.reserved_until)>Date.now())).length;
  const progress=data?.memberships?.find(m=>m.stamps>0&&m.stamps_required>0);
  if(!ready&&!progress)return null;
  return <Link to="/rewards?tab=wallet"><Wallet/><span>{ready?t('Available rewards'):progress.title||t('Your wallet')}</span>
    <strong>{ready||progress.stamps+' / '+progress.stamps_required}</strong><ArrowUpRight size={17}/></Link>;
}

export function History({home=false,billsOnly=false,children=null}) {
  const {user}=useApp();
  const [offset,setOffset]=useState(0);
  const [tab,setTab]=useState(billsOnly?'open':'receipts');
  const [showRemoved,setShowRemoved]=useState(false);
  const [actionError,setActionError]=useState('');
  const [inviteSplit,setInviteSplit]=useState(null);
  const [groups,setGroups]=useState([]);
  const [selectedGroup,setSelectedGroup]=useState('all');
  async function refreshGroups(){
    if(!CORE_V7140||home)return;
    const result=await request('/receipt-groups');
    setGroups(result.groups||[]);
  }
  useEffect(()=>{if(CORE_V7140&&!home)refreshGroups().catch(e=>setActionError(e.message))},[user?.id,home]);
  async function createGroup(){
    const name=window.prompt('New receipt group name');
    if(!name?.trim())return;
    try{await send('/receipt-groups',{name:name.trim()});await refreshGroups()}
    catch(e){setActionError(e.message)}
  }
  async function changeGroup(caseId,groupId){
    setActionError('');
    try{
      if(groupId)await send('/receipt-groups/'+groupId+'/receipts/'+caseId,{},'PUT');
      else await request('/receipt-groups/receipts/'+caseId,{method:'DELETE'});
      await reload();await refreshGroups();
    }catch(e){setActionError(e.message)}
  }
  async function renameGroup(){
    const group=groups.find(g=>String(g.id)===selectedGroup);
    if(!group)return;
    const name=window.prompt('Rename receipt group',group.name);
    if(!name?.trim())return;
    try{await send('/receipt-groups/'+group.id,{name:name.trim()},'PUT');await refreshGroups()}
    catch(e){setActionError(e.message)}
  }
  async function deleteGroup(){
    const group=groups.find(g=>String(g.id)===selectedGroup);
    if(!group||!window.confirm('Delete the group? All receipts remain saved and become ungrouped.'))return;
    try{await request('/receipt-groups/'+group.id,{method:'DELETE'});setSelectedGroup('all');await refreshGroups();await reload()}
    catch(e){setActionError(e.message)}
  }
  const historyView=tab==='archived'?(showRemoved?'removed':'archived'):'active';
  const isSplitTab=tab==='open'||tab==='settled';
  const {data,reload,error,loading}=useLoad(
    ()=>request('/history?offset='+offset+'&view='+historyView+(isSplitTab?'&split_status='+tab:'')+(CORE_V7140&&selectedGroup!=='all'?'&group_id='+encodeURIComponent(selectedGroup):'')),[offset,historyView,tab,selectedGroup]
  );
  const tabs=[['receipts','Receipts'],['open','Open'],['settled','Settled'],['archived','Archived']];
  const onTab=(value)=>{setTab(value);setOffset(0);setShowRemoved(false)};
  async function organize(kind,id,state,note){
    setActionError('');
    try{await send('/history/'+kind+'/'+id,{state,note},'PATCH');await reload()}
    catch(e){setActionError(e.message)}
  }
  async function eraseReceipt(id){
    if(!window.confirm('Permanently delete this receipt, its OCR data and its cloud copy (if applicable)? This cannot be undone.'))return;
    setActionError('');
    try{await request('/receipts/'+id,{method:'DELETE'});await deleteLocalReceipt(user.id,id).catch(()=>{});await reload()}
    catch(e){setActionError(e.message)}
  }
  function controls(kind,id,note){
    if(home)return null;
    return <div className="row no-print history-actions pruvs-v7150-history-controls">
      <button onClick={()=>{const answer=prompt(t('History note (optional)'),note||'');if(answer!==null)organize(kind,id,historyView,answer)}}><PencilLine size={14}/> {t("Note")}</button>
      {historyView!=='active'&&<button onClick={()=>organize(kind,id,'active',note||'')}>{t('Restore')}</button>}
      {historyView!=='archived'&&<button onClick={()=>organize(kind,id,'archived',note||'')}><Archive size={14}/> {t("Archive")}</button>}
      {historyView!=='removed'&&<button className="danger" onClick={()=>{
        if(confirm(t('Move this item to Removed? It remains available to other participants and in completed expense reports.')))
          organize(kind,id,'removed',note||'');
      }}><Trash2 size={14}/> {t("Remove")}</button>}
    </div>;
  }
  const merchants=groupMerchants(data).map(merchant=>({
    ...merchant,receipts:merchant.receipts.map(entry=>({
      ...entry,
      bills:entry.bills.filter(b=>!isSplitTab||b.status===tab)
    })).filter(entry=>{
      if(home)return true;
      const groupId=entry.receipt?.group_id??entry.bills?.[0]?.group_id;
      if(CORE_V7140&&selectedGroup!=='all'){
        if(selectedGroup==='ungrouped'&&groupId!=null)return false;
        if(selectedGroup!=='ungrouped'&&String(groupId)!==selectedGroup)return false;
      }
      if(isSplitTab)return entry.bills.length>0;
      if(billsOnly && tab==='receipts')return true;
      return entry.receipt||entry.bills.length;
    })
  })).filter(merchant=>merchant.receipts.length);
  if(home){
    const active=(data?.bills||[]).filter(b=>b.status==='open'&&b.token).slice(0,3);
    return <>
      <HomeWelcome user={user}>{children}</HomeWelcome>
      {error&&<Message error={error}/>}
      {loading?<Spinner/>:<div className="activity">
        {import.meta.env.VITE_PRUVS_LOYALTY_UI_ENABLED==='true'&&<WalletLink key={user.id}/>}
        {!!active.length&&<><h2>{t('Open bills')}</h2>{active.map(b=>
          <Link key={b.token} to={'/bill/'+b.token}><Users/><span>{b.source_name||t('Shared bill')}<small>{t('Your share')}</small></span><strong>{money(b.my_total,b.currency)}</strong><ArrowUpRight size={17}/></Link>)}</>}
        {!!data?.receipts?.length&&<><h2>{t('Recent receipts')}</h2>{data.receipts.slice(0,3).map(r=>
          <Link key={r.case_id} to={'/receipt/'+r.case_id}><ReceiptText/><span>{r.merchant_name||t('Receipt')}<small>{historyDate(r.scan_date||r.created_at)}</small></span><strong>{money(r.receipt_total,r.currency)}</strong><ArrowUpRight size={17}/></Link>)}</>}
      </div>}
    </>;
  }
  const visible=merchants;
  const label=home?'Recent receipts':isSplitTab?(tab==='open'?'Open shared bills':'Settled shared bills'):
    tab==='archived'?(showRemoved?'Removed records':'Archived records'):'Receipts';
  return <>
    {!home&&<Title eyebrow={t("YOUR BILL LIBRARY")}
      title={billsOnly?t('Your shared bills'):t('Your receipts and bills')}
      action={<Link className="primary" to="/upload"><ScanLine size={18}/>{t('Scan a receipt')}</Link>}/>}
    {billsOnly&&!home&&CORE_PROJECTS_ENABLED&&<div className="pruvs-project-entry"><div><strong>{t("Projects")}</strong><p className="muted">{t("Combine receipts and split bills, invite participants, and see everyone's balances.")}</p></div><Link className="primary" to="/projects">{t("Open projects")}</Link></div>}
    {error&&<Message error={error}/>}{actionError&&<Message error={actionError}/>}
    {!home&&<nav className="receipt-status-tabs" aria-label={t("Receipt and bill views" )}>
      {tabs.map(([value,title])=><button key={value} type="button" className={tab===value?'is-active':''}
        aria-current={tab===value?'page':undefined} onClick={()=>onTab(value)}>{t(title)}</button>)}
    </nav>}
    {tab==='archived'&&!home&&<div className="row wrap receipt-archive-options">
      <span className="muted">{t("Archived receipts and bills can be restored at any time.")}</span>
      <button type="button" className={showRemoved?'secondary is-active':'secondary'} onClick={()=>{setShowRemoved(v=>!v);setOffset(0)}}>
        {showRemoved?'Show archived':'Manage removed'}
      </button>
    </div>}
    <div className="section-heading"><h2>{t(label)}</h2></div>
    {loading?<Spinner/>:data&&<>
      <div className="merchant-tree" aria-label={t("Merchants and receipts" )}>
        {visible.map(merchant=><details key={merchant.key} className="merchant-group panel">
          <summary className="merchant-header">
            <span className="icon-tile"><ReceiptText size={20}/></span>
            <span className="merchant-main"><strong>{merchant.name}</strong><small>{merchant.receipts.length} {t(merchant.receipts.length===1?'receipt':'receipts')} {t("· Latest scan")} {historyDate(merchant.date)}</small></span>
            <span className="merchant-right"><span className="merchant-count">{merchant.receipts.reduce((n,e)=>n+e.bills.length,0)} {t("splits")}</span><ChevronDown size={18}/></span>
          </summary>
          <div className="merchant-receipts">
            {merchant.receipts.map(entry=>{
              const own=!!entry.receipt;
              const owned=own||!!entry.bills[0]?.source_owned;
              
              return <details key={entry.id} className="merchant-receipt">
                <summary className="merchant-receipt-header">
                  <span className="merchant-receipt-icon"><ReceiptText size={17}/></span>
                  <span className="merchant-main"><strong>{t("Receipt ·")} {historyDate(entry.date)}</strong><small>{entry.bills.length} {t(entry.bills.length===1?'split':'splits')}{!own?' · Shared with you':''}</small></span>
                  <span className="merchant-right">
                    {own&&<strong>{money(entry.receipt.receipt_total,entry.receipt.currency)}</strong>}
                    <ChevronDown size={16}/>
                  </span>
                </summary>
                <div className="merchant-receipt-content">
                  <div className="pruvs-v7150-record-actions" aria-label={t("Receipt actions")}>
                    {owned&&<Link className="secondary" to={'/receipt/'+entry.id}><ExternalLink size={14}/> {t("View")}</Link>}
                    {owned&&import.meta.env.VITE_PRUVS_LOYALTY_UI_ENABLED==='true'&&<Link className="secondary" to={'/rewards?tab=receipts&case='+entry.id}><Coins size={14}/> {t("Earn")}</Link>}
                    {CORE_PROJECTS_ENABLED&&owned&&!home&&<Link className="secondary" to="/projects"><FolderKanban size={14}/> {t("Project")}</Link>}
                    {entry.receipt&&controls('receipt',entry.id,entry.receipt.history_note)}
                    {entry.receipt&&!home&&<button type="button" className="danger pruvs-v7150-delete" title={t("Permanently delete receipt")} onClick={()=>eraseReceipt(entry.id)}><Trash2 size={14}/> {t("Delete")}</button>}
                  </div>
                  {entry.receipt?.history_note&&<p className="muted">{entry.receipt.history_note}</p>}
                  {entry.bills.length?entry.bills.map(b=><div key={b.session_id} className="merchant-split">
                    <Link to={'/bill/'+b.token} className="merchant-split-link">
                      <span className="icon-tile"><Users size={17}/></span>
                      <span className="merchant-main"><strong>{t("Split ·")} {historyDate(b.created_at||b.scan_date||entry.date)}</strong><small>{b.role==='owner'?'Created by you':'Shared with you'} · {money(b.my_total,b.currency)}</small></span>
                      <Badge>{t(b.status)}</Badge><ArrowUpRight size={17}/>
                    </Link>
                    {b.status==='open'&&b.token&&<button type="button" className="secondary pruvs-invite-merchant-action" onClick={() => setInviteSplit({ token:b.token, name:merchant.name })}><UserRoundPlus size={16}/> {t("Invite people")}</button>}
                    {b.history_note&&<p className="muted">{b.history_note}</p>}
                    <div className="pruvs-v7150-record-actions">{controls('bill',b.session_id,b.history_note)}</div>
                  </div>):<p className="muted">{t("No splits for this receipt in this view.")}</p>}
                </div>
              </details>;
            })}
          </div>
        </details>)}
      </div>
      <InviteDialog open={!!inviteSplit} onClose={() => setInviteSplit(null)} shareUrl={inviteSplit ? `${window.location.origin}/join/${encodeURIComponent(inviteSplit.token)}` : ''} billName={inviteSplit?.name || 'Shared bill'} onCopied={async value => { try { await navigator.clipboard.writeText(value); } catch { setActionError('Copy is unavailable. Select the link and copy it manually.'); } }}/>
      {!visible.length&&<Empty>{t(tab==='open'?'No open splits.':tab==='settled'?'No settled splits.':'No receipts in this view.')} {home&&<Link to="/upload">{t("Scan your first receipt")}</Link>}</Empty>}
      {home&&merchants.length>5&&<Link className="core-view-all" to="/bills">{t("View all merchants")} <ArrowUpRight size={16}/></Link>}
      {!home&&data.group_count>30&&<div className="row pager"><button disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-30))}>{t("Previous")}</button><span>{data.group_count?offset+1:0}–{Math.min(offset+30,data.group_count)} {t("of")} {data.group_count}</span><button disabled={offset+30>=data.group_count} onClick={()=>setOffset(offset+30)}>{t("Next")}</button></div>}
    </>}
  </>;
}
export function Upload() {
  const nav = useNavigate();
  const location=useLocation();
  const fromProject=new URLSearchParams(location.search).get('project_id');
  const {membership,refreshMembership,user}=useApp();
  const [file, setFile] = useState(null),
    [original, setOriginal] = useState(null),
    [preview, setPreview] = useState(''),
    [busy, setBusy] = useState(false),
    [progress, setProgress] = useState(0),
    [error, setError] = useState(''),
    [useCredits,setUseCredits] = useState(false),
    [crop, setCrop] = useState({
      x: 0,
      y: 0,
      w: 100,
      h: 100
    });
  const abort = useRef();
  const [projectOptions,setProjectOptions]=useState([]);
  const [projectId,setProjectId]=useState(fromProject||'');
  useEffect(()=>{
    if(!CORE_PROJECTS_ENABLED)return;
    request('/bill-projects').then(result=>setProjectOptions((result.projects||[]).filter(p=>['joined','owner'].includes(p.membership_status)))).catch(()=>{});
  },[user?.id]);
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  function choose(f) {
    setError('');
    if (!f) return;
    if (!['image/jpeg', 'image/png', 'image/webp', 'application/pdf'].includes(f.type)) {
      setError('Choose a JPG, PNG, WebP image or PDF.');
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      setError('Maximum file size is 10 MB.');
      return;
    }
    setFile(f);
    setOriginal(f);
    setCrop({
      x: 0,
      y: 0,
      w: 100,
      h: 100
    });
  }
  async function transform(rotate = false) {
    try {
      if (!file?.type.startsWith('image/')) throw new Error('Select an image to crop. PDF pages can be reviewed and uploaded as they are.');
      const img = await createImageBitmap(file);
      const c = document.createElement('canvas');
      if (rotate) {
        c.width = img.height;
        c.height = img.width;
        const x = c.getContext('2d');
        x.translate(c.width, 0);
        x.rotate(Math.PI / 2);
        x.drawImage(img, 0, 0);
      } else {
        // Exact same percentage system as the displayed crop frame.
        // Round pixel endpoints once so output dimensions and source bounds agree.
        const {sx,sy,sw,sh}=cropToImagePixels(crop,img.width,img.height);
        c.width=sw;
        c.height=sh;
        c.getContext('2d').drawImage(img,sx,sy,sw,sh,0,0,sw,sh);
      }
      img.close();
      const blob=await new Promise((resolve,reject)=>c.toBlob(b=>b?resolve(b):reject(new Error('Could not prepare the image.')),'image/jpeg',.92));
      setFile(new File([blob],(original?.name||'receipt').replace(/\.[^.]+$/,'')+(rotate?'-rotated':'-cropped')+'.jpg',{type:'image/jpeg'}));
      setCrop({x:0,y:0,w:100,h:100});
    } catch (e) {
      setError(e.message||'Could not edit this image. Try the original file.');
    }
  }
  async function upload() {
    if (!file || busy) return;
    setBusy(true);
    setError('');
    abort.current = new AbortController();
    try {
      // A Free scan must be writable to IndexedDB *before* OCR begins.
      // The pending copy is removed whether OCR succeeds or rejects the scan.
      if(membership?.plan==='free') await saveLocalReceipt(user.id,0,file);
      let r, savedLocally=true;
      try{r=await uploadFile(file, setProgress, abort.current.signal, {useCredits});
        try{await saveLocalReceipt(user.id,r.case_id,file)}
        catch(storageError){
          savedLocally=false;
          // Paid accounts still have their private cloud copy. A Free scan
          // must not silently claim its local copy was saved.
          if(membership?.plan==='free')throw storageError;
        }
      }finally{if(membership?.plan==='free')await deleteLocalReceipt(user.id,0).catch(()=>{});}
      await refreshMembership?.();
      if(projectId&&CORE_PROJECTS_ENABLED){
        if(!/^\d+$/.test(projectId))throw new Error('Invalid project selection.');
        try {await send('/bill-projects/'+projectId+'/items',{items:[{kind:'receipt',source_id:r.case_id}]});}
        catch(err){throw new Error('Receipt saved, but linking it to the project failed. Open Projects to attach it manually: '+err.message);}
        nav('/projects/'+projectId);
      } else nav('/receipt/' + r.case_id, {state:{...(r.duplicate?{duplicate:true,restored_original:r.restored_original}:{}),savedLocally,justScanned:!r.duplicate}});
    } catch (e) {
      if(e.status===402&&e.code==='subscription_limit'){nav(e.detail?.membership_url||'/account?limit=ocr#membership');return;}
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <><Title eyebrow={t("START WITH A SCAN")} title={t("Capture a receipt")}/><Panel>
   <div className="pruvs-v7150-scan-head">
     <ScanArt busy={busy}/>
     <strong>{t("Keep all four corners in view")}</strong>
     <label className="primary pruvs-v7150-camera"><Camera size={17}/> {t("Take photo")}<input type="file" accept="image/*" capture="environment" disabled={busy} aria-label={t("Take a receipt photo")} onChange={e=>choose(e.target.files[0])}/></label>
   </div>
   <label className="dropzone pruvs-v7150-dropzone" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!busy)choose(e.dataTransfer.files[0])}}>
     <UploadCloud size={22} aria-hidden="true"/><small>{t("JPG, PNG, WebP or PDF · up to 10 MB")}</small>
     <span className="pruvs-v7150-file-button">{t("Choose receipt")}</span><span className="pruvs-v7150-selected-file">{file?.name}</span>
     <input aria-label={t("Choose receipt file")} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" disabled={busy} onChange={e=>choose(e.target.files[0])}/>
   </label>
   {file&&<div className="capture-preview" aria-label={t("Receipt preview before processing" )}><h3>{file ? `Preview · ${file.name}` : t("Receipt preview")}</h3>{!file?<p className="muted">{t("Choose or photograph a receipt to see it here before processing.")}</p>:file.type==='application/pdf'?<iframe title={t("Receipt PDF preview")} src={preview} className="pdf-preview"/>:<><CropEditor preview={preview} crop={crop} onChange={setCrop}/><div className="row wrap"><button disabled={busy} onClick={()=>transform(false)}>{t("Apply crop")}</button><button disabled={busy} onClick={()=>transform(true)}><RotateCw size={16}/> {t("Rotate")}</button><button disabled={busy||file===original} onClick={()=>{setFile(original);setCrop({x:0,y:0,w:100,h:100})}}>{t('Restore original')}</button><button disabled={busy} onClick={()=>setCrop({x:0,y:0,w:100,h:100})}>{t('Reset selection')}</button></div></>}</div>
  }<div className="pruvs-v7150-scan-meta">
   {CORE_PROJECTS_ENABLED&&<details open={!!projectId}><summary>{t("Project")}</summary><section className="pruvs-v7150-project-choice" aria-label={t("Project assignment")}><label htmlFor="pruvs-upload-project"><FolderKanban size={17}/> {t("Project")}</label>
     <select id="pruvs-upload-project" value={projectId} disabled={busy} onChange={e=>setProjectId(e.target.value)}><option value="">{t("No project")}</option>{projectOptions.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
     <Link to="/projects">{t("Manage")}</Link></section></details>}
   {membership?.usage?.ocr&&<section className="pruvs-v7150-ocr-credits" aria-label={t("AI scanning allowance")}>
     <span className="pruvs-v7150-ocr-label"><Coins size={17}/><strong>{membership.usage.ocr.used}/{membership.usage.ocr.allowance} {t("scans")}</strong><span>· {membership.credits||0} {t("PC")}</span></span>
     <small>{membership.usage.ocr.remaining>0?`${membership.usage.ocr.remaining} ${t('scans left')}`:t('Monthly allowance used · extra scan 2 PC')}</small>
     <label className="pruvs-v7150-credit-opt"><input type="checkbox" checked={useCredits} onChange={e=>setUseCredits(e.target.checked)}/><span>{t("Use 2 PC only if the allowance is exhausted")}</span></label>
   </section>}
   </div>
   {error&&<Message error={error}/>}{file&&<button className="primary full" disabled={!file||busy} onClick={upload}>{busy?progress<100?`${t('Uploading securely')} ${progress}%`:t("Reading your receipt…"):t("Process receipt")}</button>}<ProcessingStatus busy={busy} progress={progress} />{busy&&<><progress max="100" value={progress}/><button onClick={()=>abort.current.abort()}>{t("Cancel upload")}</button><p className="muted">{t("After upload finishes, processing can continue on the server. You can check History.")}</p></>}</Panel></>;

}
export function Receipt() {
  const location = useLocation();
  const {
      id
    } = useParams(),
    nav = useNavigate(),
    {
      config,user
    } = useApp();
  const {
    data: r,
    error,
    loading,
    reload
  } = useLoad(() => request('/receipts/' + id), [id]);
  const [localAvailable,setLocalAvailable]=useState(false);
  React.useEffect(()=>{let alive=true;if(user?.id&&id)getLocalReceipt(user.id,id).then(v=>{if(alive)setLocalAvailable(!!v)}).catch(()=>{});return()=>{alive=false}},[user?.id,id]);
  const [people, setPeople] = useState(2),
    [currency, setCurrency] = useState('RON'),
    [actionError, setError] = useState(''),
    [busy, setBusy] = useState(false);
  async function restore(file) {
    if (!file) return;
    if (!['image/jpeg','image/png','image/webp','application/pdf'].includes(file.type) || file.size > 10 * 1024 * 1024) {
      setError(t('Choose a JPG, PNG, WebP image or PDF up to 10 MB.'));
      return;
    }
    await run(async () => {
      const form = new FormData();
      form.append('file', file);
      await request('/receipts/' + id + '/original/restore', {method:'POST',body:form});
      await reload();
    });
  }
  async function run(fn) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (loading) return <Spinner />;
  if (error) return <Message error={error} />;
  if (!r) return null;
  return <><Title eyebrow={t("RECEIPT REVIEW" )} title={r.merchant_name} action={r.storage_mode==='local'?<button className="secondary" disabled={!localAvailable} onClick={()=>downloadLocalReceipt(user.id,id).catch(e=>setError(e.message))}>{t('Download saved copy')}</button>:r.original_available&&<a className="secondary" href={'/api/v1/receipts/' + id + '/original'} target="_blank" rel="noreferrer">{t("Download saved copy")}</a>}>{r.original_filename} · {t(r.status.replaceAll('_', ' '))}</Title>{location.state?.restored_original?<Message>{t('This receipt was already saved. Your uploaded copy restored the missing document without OCR.')}</Message>:location.state?.duplicate&&<Message error={t('This receipt is already saved. We opened the existing receipt and did not send it to OCR again.')} />}{r.storage_mode==='local'&&!localAvailable&&<Message error="The original receipt is available only on the device where it was scanned. Browser data clearing can erase this local copy."/>}{!r.original_available&&r.storage_mode!=='local'&&<Panel title={t('Document copy missing')}><p>{t('The saved receipt details remain, but its image or PDF is missing from storage. Choose your copy of this receipt to restore the download without OCR.')}</p><label className="secondary">{busy?t('Restoring…'):t('Restore saved document')} <input aria-label={t('Restore saved document')} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" disabled={busy} onChange={e=>{restore(e.target.files[0]);e.target.value=''}} /></label></Panel>}{actionError && <Message error={actionError} />}
 <ReceiptReviewGuide matched={Math.abs(r.receipt_total-r.calculated_total)<=.02} currency={r.currency}/>
 {Math.abs(r.receipt_total - r.calculated_total) > .02 && <Message error={t("The extracted items do not match the receipt total. Review the original receipt before splitting.")} />}
 <ReceiptPaper receipt={r} />
 {!/^[A-Z]{3}$/.test(r.currency) && r.items.length > 0 && <Panel title={t("Confirm the currency")}><p>{t("The receipt currency could not be identified.")}</p><select value={currency} onChange={e => setCurrency(e.target.value)}>{Object.entries(config?.currencies || {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select><button disabled={busy} onClick={() => run(async () => {
        await send('/receipts/' + id + '/currency', {
          currency
        }, 'PUT');
        await reload();
      })}>{t("Save currency")}</button></Panel>}
 {r.active_split?.token ? <Panel title={t('Shared bill in progress')}>
   <p className="muted">{t("This receipt already has an open split. Continue that session to keep all participant selections and balances together.")}</p>
   <Link className="primary" to={'/bill/'+encodeURIComponent(r.active_split.token)}>{t("Continue existing split")} <ArrowUpRight size={17}/></Link>
 </Panel> : <Panel title={t("Share this bill" )}><p>{t("Include yourself in the total number of people.")}</p><div className="people-action party"><div className="party-size">
  <button type="button" aria-label={t('Remove a person')} disabled={busy||people<=1} onClick={()=>setPeople(people-1)}><Minus size={18}/></button>
  <Field label={t("People")} type="number" min="1" max="20" value={people} onChange={e => setPeople(Number(e.target.value))} />
  <button type="button" aria-label={t('Add a person')} disabled={busy||people>=20} onClick={()=>setPeople(people+1)}><Plus size={18}/></button>
  </div><button className="primary" disabled={busy || !Number.isInteger(people) || people<1 || people>20 || !r.items.length || r.status==='needs_review' || Math.abs(r.receipt_total-r.calculated_total)>.05 || !/^[A-Z]{3}$/.test(r.currency)} onClick={() => run(async () => {
          const s = await send('/receipts/' + id + '/split', {
            people
          });
          nav('/bill/' + s.token + (people>1?'?view=people':''));
        })}>{t("Start split bill")} <ArrowUpRight size={17} /></button></div></Panel> }</>;
}
