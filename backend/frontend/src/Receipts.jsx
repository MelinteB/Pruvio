import {cropReceipt} from './receiptAutoCrop.mjs';
import ReceiptCamera from './ReceiptCamera';
import ReceiptReview from './ReceiptReview';
import './customer-code-v12.css';
import {useReceiptPosition,savedPosition,point} from './receiptPosition';
import {Segments,ReceiptRow,Original} from './ReceiptLibrary';
import {SlidersHorizontal} from 'lucide-react';
import {Mark} from './Motion';
import {ScanArt} from './Pocket';
import { t,getLanguage } from "./i18n";
import React, { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowUpRight, ScanLine, ReceiptText, Users, UploadCloud, RotateCw, ChevronDown, CalendarDays, UserRoundPlus, Minus, Plus, Wallet, FolderKanban, Coins, PencilLine, Archive, Trash2, ExternalLink } from 'lucide-react';
import { request, send, uploadFile, money } from './api';
import { useApp, useLoad, Title, Panel, Spinner, Message, Field, Badge, Empty } from './common';
import CropEditor, {cropToImagePixels} from './CropEditor';
import { ReceiptPaper } from './ReceiptPaper';
import ScanProgress from './ScanProgress';
import { HomeWelcome } from './professional/BrandExperience';
import HomeActivity from './professional/HomeActivity';
import { CaptureGuide } from './professional/CorePages';
import InviteDialog from './professional/InviteDialog';
import {saveLocalReceipt,deleteLocalReceipt,getLocalReceipt} from './localReceipts';
import HomeCampaignBoundary from './HomeCampaignBoundary';
const validRows=value=>Array.isArray(value)?value.filter(row=>row&&typeof row==='object'&&!Array.isArray(row)):[];
const CORE_V7140 = import.meta.env.VITE_PRUVS_CORE_V7140_ENABLED === 'true';
const CORE_PROJECTS_ENABLED = import.meta.env.VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED === 'true';
export function groupHistory(data){
  const grouped=new Map();
  for(const r of validRows(data?.receipts))grouped.set(r.case_id,{receipt:r,bills:[]});
  for(const b of validRows(data?.bills)){if(!grouped.has(b.case_id))grouped.set(b.case_id,{receipt:null,bills:[]});grouped.get(b.case_id).bills.push(b)}
  return (Array.isArray(data?.group_order)?data.group_order:[...grouped.keys()]).map(id=>({id,...grouped.get(id)})).filter(g=>g.receipt||g.bills?.length);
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
  const ready=validRows(data?.rewards).filter(r=>r.status==='available'||(r.status==='reserved'&&Date.parse(r.reserved_until)>Date.now())).length;
  const progress=validRows(data?.memberships).find(m=>m.stamps>0&&m.stamps_required>0);
  if(!ready&&!progress)return null;
  return <Link to="/rewards?tab=wallet"><Wallet/><span>{ready?t('Available rewards'):progress.title||t('Your wallet')}</span>
    <strong>{ready||progress.stamps+' / '+progress.stamps_required}</strong><ArrowUpRight size={17}/></Link>;
}

// Scope transient search and scroll to a single browser entry and signed-in user.
const libraryVisits=new Map();
export function History(props){
  const location=useLocation();
  const {user}=useApp();
  const visit=user.id+':history-v2:'+location.pathname+':'+location.key;
  return <Library key={visit} visit={visit} {...props}/>;
}
function Library({home=false,billsOnly=false,children=null,visit}) {
  const saved=useRef(libraryVisits.get(visit)||{}).current;
  const [origin,setOrigin]=useState(saved.origin||'all');
  const [query,setQuery]=useState(saved.query||'');
  const [merchant,setMerchant]=useState(query);
  const [advanced,setAdvanced]=useState(saved.advanced||false);
  useEffect(()=>{
    if(merchant===query)return;
    const timer=setTimeout(()=>{setOffset(0);setMerchant(query)},350);
    return ()=>clearTimeout(timer);
  },[query,merchant]);
  const {user}=useApp();
  const [offset,setOffset]=useState(saved.offset||0);
  const [tab,setTab]=useState(saved.tab||'receipts');
  const [showRemoved,setShowRemoved]=useState(saved.showRemoved||false);
  const [actionError,setActionError]=useState('');
  const [inviteSplit,setInviteSplit]=useState(null);
  const [groups,setGroups]=useState([]);
  const [selectedGroup,setSelectedGroup]=useState(saved.selectedGroup||'all');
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
  const historyView=tab==='archived'?(showRemoved?'removed':'archived'):'all';
  const isSplitTab=tab==='open'||tab==='settled';
  const {data,reload,error,loading}=useLoad(
    ()=>request(home?'/home-activity?compact=true':'/history?compact=true&offset='+offset+'&view='+historyView+(origin!=='all'?'&origin='+origin:'')+(merchant.trim()?'&merchant='+encodeURIComponent(merchant.trim()):'')+(isSplitTab?'&split_status='+tab:'')+(CORE_V7140&&selectedGroup!=='all'?'&group_id='+encodeURIComponent(selectedGroup):'')),[offset,historyView,tab,selectedGroup,origin,merchant]
  );
  useEffect(()=>{
    if(!home)return;
    let lastRefresh=Date.now();
    const refreshVisible=()=>{if(!document.hidden&&Date.now()-lastRefresh>=30000){lastRefresh=Date.now();reload()}};
    window.addEventListener('focus',refreshVisible);
    document.addEventListener('visibilitychange',refreshVisible);
    return()=>{window.removeEventListener('focus',refreshVisible);document.removeEventListener('visibilitychange',refreshVisible);};
  },[home,user?.id]);
  useEffect(()=>{
    if(home)return;
    const remember=()=>{
      if(libraryVisits.size>=20&&!libraryVisits.has(visit))libraryVisits.delete(libraryVisits.keys().next().value);
      libraryVisits.set(visit,{offset,tab,showRemoved,origin,query:merchant,advanced,selectedGroup,y:window.scrollY});
    };
    remember();
    window.addEventListener('scroll',remember,{passive:true});
    return ()=>window.removeEventListener('scroll',remember);
  },[visit,offset,tab,showRemoved,origin,merchant,advanced,selectedGroup,home]);
  useEffect(()=>{
    if(!loading&&data&&saved.y){window.scrollTo(0,saved.y);saved.y=0}
    if(!loading&&data&&offset&&offset>=data.group_count)setOffset(Math.max(0,offset-30));
  },[data,loading,offset,saved]);
  const tabs=[['receipts','All'],['archived','Archived']];
  const onTab=(value)=>{setTab(value);setOffset(0);setShowRemoved(false)};
  async function organize(kind,id,state,note){
    setActionError('');
    try{await send('/history/'+kind+'/'+id,{state,note},'PATCH');await reload()}
    catch(e){setActionError(e.message)}
  }
  async function eraseReceipt(id){
    if(!window.confirm(t('Permanently delete this receipt, its OCR data and its cloud copy (if applicable)? This cannot be undone.')))return;
    setActionError('');
    try{await request('/receipts/'+id,{method:'DELETE'});await deleteLocalReceipt(user.id,id).catch(()=>{});await reload()}
    catch(e){setActionError(e.message)}
  }
  function controls(kind,id,note,state){
    if(home)return null;
    return <div className="row no-print history-actions pruvs-v7150-history-controls">
      <button onClick={()=>{const answer=prompt(t('History note (optional)'),note||'');if(answer!==null)organize(kind,id,state,answer)}}><PencilLine size={14}/> {t("Note")}</button>
      {state!=='active'&&<button onClick={()=>organize(kind,id,'active',note||'')}>{t('Restore')}</button>}
      {state!=='archived'&&<button onClick={()=>organize(kind,id,'archived',note||'')}><Archive size={14}/> {t("Archive")}</button>}
      {state!=='removed'&&<button className="danger" onClick={()=>{
        if(confirm(t('Move this item to Removed? It remains available to other participants and in completed expense reports.')))
          organize(kind,id,'removed',note||'');
      }}><Trash2 size={14}/> {t("Remove")}</button>}
    </div>;
  }
  if(home){
    const activity=<HomeActivity data={data} error={error} loading={loading} onRetry={reload} formatDate={historyDate}>
      {import.meta.env.VITE_PRUVS_LOYALTY_UI_ENABLED==='true'&&<WalletLink key={user.id}/>}
    </HomeActivity>;
    return <HomeWelcome activeBill={validRows(data?.bills).find(b=>b.status==='open'&&b.token)} firstVisit={!!data&&!error&&!data.bills?.length&&!data.receipts?.length} user={user} activity={activity}>{children&&<HomeCampaignBoundary>{children}</HomeCampaignBoundary>}</HomeWelcome>;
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
  const byId=new Map(merchants.flatMap(m=>m.receipts.map(entry=>[entry.id,entry])));
  const visible=data?.group_order?data.group_order.map(id=>byId.get(id)).filter(Boolean):
    [...byId.values()].sort((a,b)=>String(b.date).localeCompare(String(a.date)));
  return <>
    <Title title={t('Receipt history')} action={<Link className="primary" to="/upload"><ScanLine size={18}/>{t('Scan')}</Link>}/>
    <p className="muted">{t("Your chronological record of scans and shared receipts. Manage live splits in Bills.")}</p><Segments label="Receipt origin" options={[['all','All'],['mine','My scans'],['received','Shared with me']]} value={origin}
      select={value=>{setOrigin(value);setOffset(0)}}/>
    <div className="library-tools">
      <input type="search" maxLength={180} placeholder={t('Search merchants')} aria-label={t('Search merchants')} value={query} onChange={e=>setQuery(e.target.value)}/>
      <button type="button" aria-expanded={advanced} aria-controls="library-options" onClick={()=>setAdvanced(!advanced)}>
        <SlidersHorizontal size={17}/>{t(tab==='receipts'?'Filters':showRemoved?'Removed':tabs.find(([id])=>id===tab)[1])}
      </button>
    </div>
    <div id="library-options" hidden={!advanced}>
      <Segments label="Receipt and bill views" options={tabs} value={tab} select={onTab}/>
      {tab==='archived'&&<button type="button" className="secondary" onClick={()=>{setShowRemoved(v=>!v);setOffset(0)}}>
        {t(showRemoved?'Show archived':'Manage removed')}
      </button>}
    </div>
    {error&&<><Message error={error}/><button onClick={reload}>{t('Retry')}</button></>}
    {actionError&&<Message error={actionError}/>}
    {loading?<Spinner/>:data&&!error&&<>
      <section className="library-list" aria-label={t('Receipts')} key={origin+tab+merchant+offset}>
        {visible.map(entry=>{
          const owned=!!entry.receipt||entry.bills.some(b=>b.source_owned);
          return <ReceiptRow key={entry.id} entry={entry} formatDate={historyDate} preferBill={isSplitTab}>
                  {entry.receipt?.history_state==='archived'&&<Badge>{t('Archived')}</Badge>}
                  <div className="pruvs-v7150-record-actions" aria-label={t("Receipt actions")}>
                    {owned&&<Link className="secondary" to={'/receipt/'+entry.id}><ExternalLink size={14}/> {t("View")}</Link>}
                    {owned&&import.meta.env.VITE_PRUVS_LOYALTY_UI_ENABLED==='true'&&<Link className="secondary" to={'/rewards?tab=receipts&case='+entry.id}><Coins size={14}/> {t("Earn")}</Link>}
                    {CORE_PROJECTS_ENABLED&&owned&&!home&&<Link className="secondary" to="/projects"><FolderKanban size={14}/> {t("Project")}</Link>}
                    {entry.receipt&&controls('receipt',entry.id,entry.receipt.history_note,entry.receipt.history_state||'active')}
                    {entry.receipt&&!home&&<button type="button" className="danger pruvs-v7150-delete" title={t("Permanently delete receipt")} onClick={()=>eraseReceipt(entry.id)}><Trash2 size={14}/> {t("Delete")}</button>}
                  </div>
                  {entry.receipt?.history_note&&<p className="muted">{entry.receipt.history_note}</p>}
                  {entry.bills.length?entry.bills.map(b=><div key={b.session_id} className="merchant-split">
                    <Link to={'/bill/'+b.token} className="merchant-split-link">
                      <span className="icon-tile"><Users size={17}/></span>
                      <span className="merchant-main"><strong>{t("Split ·")} {historyDate(b.created_at||b.scan_date||entry.date)}</strong><small>{t(b.role==='owner'?'Created by you':'Shared with you')} · {money(b.my_total,b.currency)}</small></span>
                      <Badge>{t(b.status==='settled'?'Closed':b.status)}</Badge><ArrowUpRight size={17}/>
                    </Link>
                    
                    {b.history_state==='archived'&&<Badge>{t('Archived')}</Badge>}
                    {b.history_note&&<p className="muted">{b.history_note}</p>}
                    {controls('bill',b.session_id,b.history_note,b.history_state||'active')}
                  </div>):<p className="muted">{t("No splits for this receipt in this view.")}</p>}
          </ReceiptRow>
        })}
      </section>
      <InviteDialog open={!!inviteSplit} onClose={() => setInviteSplit(null)} shareUrl={inviteSplit ? `${window.location.origin}/join/${encodeURIComponent(inviteSplit.token)}` : ''} billName={inviteSplit?.name || 'Shared bill'} onCopied={async value => { try { await navigator.clipboard.writeText(value); } catch { setActionError(t('Copy is unavailable. Select the link and copy it manually.')); } }}/>
      {!visible.length&&<Empty>{t(tab==='open'?'No open splits.':tab==='settled'?'No settled splits.':'No receipts in this view.')} {home&&<Link to="/upload">{t("Scan your first receipt")}</Link>}</Empty>}
      {!home&&data.group_count>30&&<div className="row pager"><button disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-30))}>{t("Previous")}</button><span>{data.group_count?offset+1:0}–{Math.min(offset+30,data.group_count)} {t("of")} {data.group_count}</span><button disabled={offset+30>=data.group_count} onClick={()=>setOffset(offset+30)}>{t("Next")}</button></div>}
    </>}
    {billsOnly&&CORE_PROJECTS_ENABLED&&<Link className="resume-project" to="/projects"><Mark kind="projects" small/>{t("Open projects")}<ArrowUpRight size={18}/></Link>}
  </>;
}
export function Upload() {
  const [review,setReview]=useState(null);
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
  const scanPosition=useReceiptPosition();
  const revision=useRef(0);
  const [detecting,setDetecting]=useState(false);
  const [autoFile,setAutoFile]=useState(null);
  useEffect(()=>()=>{revision.current++},[]);
  const fix=scanPosition.state;
  const [shareLocation,setShareLocation]=useState(false);
  function resetLocation(){
    setShareLocation(false);
    scanPosition.reset();
  }
  const invalidPosition=!!fix.gps&&!point(fix);
  const ro=getLanguage()==='ro';
  const abort = useRef();
  const [retryIn,setRetryIn]=useState(0);
  const leaving=useRef(false);
  useEffect(()=>{leaving.current=false;return ()=>{leaving.current=true}},[]);
  const [projectOptions,setProjectOptions]=useState([]);
  const [projectId,setProjectId]=useState(fromProject||'');
  useEffect(()=>{
    if(!CORE_PROJECTS_ENABLED)return;
    request('/bill-projects').then(result=>setProjectOptions((result.projects||[]).filter(p=>['joined','owner'].includes(p.membership_status)))).catch(()=>{});
  },[user?.id]);
  useEffect(() => {
    if (!file || detecting) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file,detecting]);
  async function autoCrop(f){
    const token=++revision.current;
    setDetecting(true);
    try{
      const result=await cropReceipt(f);
      if(token!==revision.current)return;
      setAutoFile(result===f?null:result);
      setFile(result);
      setCrop({x:0,y:0,w:100,h:100});
    }finally{if(token===revision.current)setDetecting(false);}
  }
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
    setReview(null);
    resetLocation();
    revision.current++;
    setAutoFile(null);
    setDetecting(false);
    setFile(f);
    if(f.type.startsWith('image/')&&typeof createImageBitmap==='function')void autoCrop(f);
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
      setReview(null);
      setFile(new File([blob],(original?.name||'receipt').replace(/\.[^.]+$/,'')+(rotate?'-rotated':'-cropped')+'.jpg',{type:'image/jpeg'}));
      setCrop({x:0,y:0,w:100,h:100});
    } catch (e) {
      setError(e.message||'Could not edit this image. Try the original file.');
    }
  }
  async function upload(correction=null) {
    if (abort.current || !file || busy || detecting || fix.loading || invalidPosition) return;
    setProgress(0);
    setBusy(true);
    setError('');
    abort.current = new AbortController();
    try {
      // A Free scan must be writable to IndexedDB *before* OCR begins.
      // The pending copy is removed whether OCR succeeds or rejects the scan.
      if(membership?.plan==='free') await saveLocalReceipt(user.id,0,file);
      let r, savedLocally=true;
      try{if(leaving.current||abort.current.signal.aborted)throw new Error(t('Upload cancelled.'));
        r=await uploadFile(file, setProgress, abort.current.signal, {ownerId:user.id,useCredits,review:correction,guidedReview:true,ro,onWait:setRetryIn,canRetry:()=>!leaving.current,
          adminLocation:shareLocation&&fix.gps&&point(fix)
            ?{...point(fix),source:fix.source==='manual'?'manual':'device'}:undefined});
        setProgress(101);
        if(r?.status==='review_required'&&r.review){setReview(r.review);return;}
        if(!r?.case_id)throw new Error(getLanguage()==='ro'?'Verifică totalul și fotografiază toate prețurile.':'Check the total and include all printed prices.');
        try{await saveLocalReceipt(user.id,r.case_id,file,r.duplicate?(await getLocalReceipt(user.id,r.case_id))?.position:savedPosition(scanPosition.state))}
        catch(storageError){
          savedLocally=false;
          // Paid accounts still have their private cloud copy. A Free scan
          // must not silently claim its local copy was saved.
          if(membership?.plan==='free')throw storageError;
        }
      }finally{if(membership?.plan==='free')await deleteLocalReceipt(user.id,0).catch(()=>{});}
      if(leaving.current)return;
      setReview(null);
      await refreshMembership?.();
      if(leaving.current)return;
      if(projectId&&CORE_PROJECTS_ENABLED){
        if(!/^\d+$/.test(projectId))throw new Error('Invalid project selection.');
        try {await send('/bill-projects/'+projectId+'/items',{items:[{kind:'receipt',source_id:r.case_id}]});}
        catch(err){throw new Error('Receipt saved, but linking it to the project failed. Open Projects to attach it manually: '+err.message);}
        if(!leaving.current)nav('/projects/'+projectId);
      } else nav('/receipt/' + r.case_id, {state:{...(r.duplicate?{duplicate:true,restored_original:r.restored_original}:{}),savedLocally,justScanned:!r.duplicate}});
    } catch (e) {
      if(leaving.current)return;
      if(e.code==='receipt_review'&&e.detail?.review){setReview(e.detail.review);return;}
      if(e.status===402&&e.code==='subscription_limit'){nav(e.detail?.membership_url||'/account?limit=ocr#membership');return;}
      setError(e.message);
    } finally {
      abort.current=null;
      setRetryIn(0);
      setBusy(false);
    }
  }
  const wait = busy && <ScanProgress retryIn={retryIn} upload={progress} saving={!!review} ro={ro} cancel={()=>abort.current?.abort()}/>;
  if(review)return <Panel>{wait}<ReceiptReview draft={review} busy={busy} submit={upload}
    preview={preview} pdf={file?.type==='application/pdf'} error={error}
    cancel={()=>{setReview(null);setError('')}}/></Panel>;
  return <>{wait}<Title eyebrow={t("START WITH A SCAN")} title={t("Capture a receipt")}/><Panel>
   <div className="pruvs-v7150-scan-head">
     <div className={busy?"paper-capture scanning":"paper-capture"} aria-hidden="true"><span className="cutout camera"/></div>
     <strong role="status">{t(busy?(progress<100?"Uploading securely":"Reading your receipt…"):file?"Receipt selected":"Keep all four corners in view")}</strong>
     <ReceiptCamera ro={ro} busy={busy} choose={choose}/>
   </div>
   <label className="dropzone pruvs-v7150-dropzone" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!busy)choose(e.dataTransfer.files[0])}}>
     <UploadCloud size={22} aria-hidden="true"/><small>{t("JPG, PNG, WebP or PDF · up to 10 MB")}</small>
     <span className="pruvs-v7150-file-button">{t("Choose receipt")}</span><span className="pruvs-v7150-selected-file">{file?.name}</span>
     <input aria-label={t("Choose receipt file")} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" disabled={busy} onChange={e=>choose(e.target.files[0])}/>
   </label>
   {file?.type.startsWith('image/')&&<div className="receipt-position">
     <small>{ro?'Opțional pentru recompense. Locația se salvează pe acest dispozitiv cu bonul.':'Optional for rewards. Store location with this receipt on this device.'}</small>
     <button type="button" className="secondary" disabled={busy} onClick={()=>scanPosition.state.gps||scanPosition.state.loading?resetLocation():scanPosition.refresh()}>
       {scanPosition.state.loading?t("Cancel"):scanPosition.state.gps?(ro?'Elimină locația':'Remove location'):(ro?'Adaugă locația GPS':'Add GPS location')}
     </button>
     {fix.loading&&<small role="status">{t("Finding location…")}</small>}
     {fix.failed&&<small role="alert">{ro?'GPS indisponibil. Permite accesul la locație sau continuă fără GPS.':'GPS unavailable. Allow location access or continue without GPS.'}</small>}
     {fix.gps&&<>
       <label className="check"><input type="checkbox" checked={shareLocation} disabled={busy||fix.loading}
         onChange={e=>setShareLocation(e.target.checked)}/>
         {ro?'Salvează coordonatele afișate pe server pentru administratorii Pruvs, împreună cu acest bon.':'Save the displayed coordinates on the server with this receipt for Pruvs admins.'}
       </label>
       <div className="receipt-pair">{['latitude','longitude'].map(key=><label key={key}>{t(key==='latitude'?'Latitude':'Longitude')}
         <input type="text" autoComplete="off" disabled={busy||fix.loading} value={fix[key]} onChange={e=>{setShareLocation(false);scanPosition.edit(key,e.target.value)}}/>
       </label>)}</div>
       {invalidPosition&&<small role="alert">{ro?'Verifică latitudinea (±90) și longitudinea (±180).':'Check latitude (±90) and longitude (±180).'}</small>}
       <button type="button" className="secondary" disabled={busy||fix.loading} onClick={()=>{setShareLocation(false);scanPosition.refresh()}}>{ro?'Actualizează prin GPS':'Refresh GPS'}</button>
     </>}
   </div>}
   {detecting?<p role="status">{ro?'Detectăm marginile bonului…':'Finding receipt edges…'}</p>:file&&<div className="capture-preview" aria-label={t("Receipt preview before processing" )}><h3>{file ? t("Receipt preview")+' · '+file.name : t("Receipt preview")}</h3>{!file?<p className="muted">{t("Choose or photograph a receipt to see it here before processing.")}</p>:file.type==='application/pdf'?<iframe title={t("Receipt PDF preview")} src={preview} className="pdf-preview"/>:<>{file===autoFile&&<p role="status">{ro?'Bon decupat automat. Verifică primul produs, prețurile din dreapta și totalul.':'Auto-cropped. Check the first item, right-hand prices and total.'}</p>}<CropEditor preview={preview} crop={crop} onChange={setCrop}/><div className="row wrap"><button disabled={busy} onClick={()=>transform(false)}>{t("Apply crop")}</button><button disabled={busy} onClick={()=>transform(true)}><RotateCw size={16}/> {t("Rotate")}</button><button disabled={busy||file===original} onClick={()=>{setReview(null);setFile(original);setCrop({x:0,y:0,w:100,h:100})}}>{t('Restore original')}</button><button disabled={busy} onClick={()=>setCrop({x:0,y:0,w:100,h:100})}>{t('Reset selection')}</button></div></>}</div>
  }<div className="pruvs-v7150-scan-meta">
   {CORE_PROJECTS_ENABLED&&<details open={!!projectId}><summary>{t("Project")}</summary><section className="pruvs-v7150-project-choice" aria-label={t("Project assignment")}><label htmlFor="pruvs-upload-project"><FolderKanban size={17}/> {t("Project")}</label>
     <select id="pruvs-upload-project" value={projectId} disabled={busy} onChange={e=>setProjectId(e.target.value)}><option value="">{t("No project")}</option>{projectOptions.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
     <Link to="/projects">{t("Manage")}</Link></section></details>}
   {membership?.usage?.ocr&&<section className="pruvs-v7150-ocr-credits" aria-label={t("AI scanning allowance")}>
     <span className="pruvs-v7150-ocr-label"><Coins size={17}/><strong>{membership.usage.ocr.used}/{membership.usage.ocr.allowance} {t("scans")}</strong><span>· {membership.credits||0} {t("PC")}</span></span>
     <small>{membership.usage.ocr.remaining>0?`${membership.usage.ocr.remaining} ${t(membership.usage.ocr.remaining===1?'scan left':'scans left')}`:t('Monthly allowance used · extra scan 2 PC')}</small>
     <label className="pruvs-v7150-credit-opt"><input type="checkbox" checked={useCredits} onChange={e=>setUseCredits(e.target.checked)}/><span>{t("Use 2 PC only if the allowance is exhausted")}</span></label>
   </section>}
   </div>
   {error&&<div role="alert" ref={el=>el?.scrollIntoView?.({block:'center'})} style={{padding:14,border:'1px solid currentColor',borderRadius:14,marginBottom:12}}>
     <strong>{error}</strong>
     {file&&<p>{getLanguage()==='ro'?'Verifică dacă se văd totalul și prețurile din dreapta. Evită reflexiile și păstrează toate rândurile în cadru.':'Check that the total and right-hand prices are visible. Avoid glare and keep every row in the frame.'}</p>}
   </div>}{file&&!detecting&&<small className="muted" style={{display:'block',marginBlock:8}}>{ro?'Dacă rezultatul Azure este neclar, bonul este trimis la OpenAI pentru o a doua citire.':'If Azure can’t reconcile the items, the receipt is sent to OpenAI for a second reading.'}</small>}{file&&<button className="primary full" disabled={!file||busy||detecting||scanPosition.state.loading||invalidPosition} onClick={()=>upload()}>{busy?progress<100?`${t('Uploading securely')} ${progress}%`:t("Reading your receipt…"):t("Process receipt")}</button>}</Panel></>;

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
  const [view,setView]=useState('overview');
  const [split,setSplit]=useState(null);
  const token=r?.active_split?.token;
  useEffect(()=>{
    let active=true;
    setSplit(null);
    if(token)request('/bills/'+encodeURIComponent(token)).then(data=>{if(active&&data.case_id===r.case_id)setSplit(data)}).catch(()=>{});
    return ()=>{active=false};
  },[token]);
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
  const mine=split?.participants?.find(person=>person.participant_id===split.my_participant_id);
  return <div className="receipt-focus">
    <header className="receipt-heading">
      <span className="cutout camera" aria-hidden="true"/>
      <div><h1>{r.merchant_name==='Receipt'?t('Receipt'):r.merchant_name}</h1>
      <small>{t('My scan')}{r.scan_date&&' · '+historyDate(r.scan_date)}{r.has_split&&' · '+t('Shared')}</small></div>
      <strong>{money(r.receipt_total,r.currency)}</strong>
    </header>
    {r.discount_detected&&<small>{getLanguage()==='ro'?'Reducere detectată pe bon':'Discount detected on receipt'}</small>}
    <Segments label="Receipt" options={[['overview','Overview'],['items','Items'],['original','Original']]} value={view} select={setView}/>
    {location.state?.restored_original?<Message>{t('This receipt was already saved. Your uploaded copy restored the missing document without OCR.')}</Message>:location.state?.duplicate&&<Message error={t('This receipt is already saved. We opened the existing receipt and did not send it to OCR again.')} />}{r.storage_mode==='local'&&!localAvailable&&<Message error={t('The original receipt is available only on the device where it was scanned. Browser data clearing can erase this local copy.')}/>}{!r.original_available&&r.storage_mode!=='local'&&<Panel title={t('Document copy missing')}><p>{t('The saved receipt details remain, but its image or PDF is missing from storage. Choose your copy of this receipt to restore the download without OCR.')}</p><label className="secondary">{busy?t('Restoring…'):t('Restore saved document')} <input aria-label={t('Restore saved document')} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" disabled={busy} onChange={e=>{restore(e.target.files[0]);e.target.value=''}} /></label></Panel>}{actionError && <Message error={actionError} />}
 <div className="receipt-pane" key={view}>
 {view==='original'?<Original receipt={r} uid={user.id} id={id}/>:view==='items'?<>
   <ReceiptPaper receipt={r} split={split}/>
   {token&&<Link className="primary" to={'/bill/'+encodeURIComponent(token)}>{t('Continue existing split')}</Link>}
 </>:<>
 <div className="receipt-meta"><button onClick={()=>setView('items')}>{t('Items')} · {r.items.length} <ArrowUpRight size={16}/></button>
 <span>{t(r.status==='needs_review'?'Check receipt':r.status.replaceAll('_',' '))}</span></div>
 {split&&mine&&<section className="receipt-share">
   <strong>{t('Your share')} · {money(mine.total,split.currency)}</strong>
   <p><Users size={16}/> {split.participants.map(p=>p.display_name).join(' · ')}</p>
 </section>}
 {Math.abs(r.receipt_total - r.calculated_total) > .02 && <Message error={t("The extracted items do not match the receipt total. Review the original receipt before splitting.")} />}

 {!/^[A-Z]{3}$/.test(r.currency) && r.items.length > 0 && <Panel title={t("Confirm the currency")}><p>{t("The receipt currency could not be identified.")}</p><select value={currency} onChange={e => setCurrency(e.target.value)}>{Object.entries(config?.currencies || {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select><button disabled={busy} onClick={() => run(async () => {
        await send('/receipts/' + id + '/currency', {
          currency
        }, 'PUT');
        await reload();
      })}>{t("Save currency")}</button></Panel>}
 {r.active_split?.token ? <Panel title={t('Shared bill in progress')}>
  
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
        })}>{t("Start split bill")} <ArrowUpRight size={17} /></button></div></Panel> }</>}</div></div>;
}
