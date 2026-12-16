import {readMinor} from './saleAmount.js';
import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { LayoutDashboard, Store, Gift, ScanLine, Sparkles, Plug, ShieldCheck, LogOut, Menu, X, Plus, Check, ArrowUpRight, Clock, MapPin, ChevronRight, CircleCheck, AlertCircle } from 'lucide-react';
import './style.css';
import '../../shared_ui/pruvs-2027-tokens.css';
import './business-2027.css';
import './business-v0615-brand.css';
import './business-v0616-responsive.css';
import PromotionConsole from './PromotionConsole';
import MerchantOverview from './MerchantOverview.jsx';
import ReceiptInbox from './ReceiptInbox';
import ReceiptPackageNotifications from './ReceiptPackageNotifications.jsx';
import CustomerDemo from './CustomerDemo.jsx';
import ProgramManager from './ProgramManager.jsx';
import AdminWorkspace from './AdminWorkspace.jsx';
import TeamAccounts from './TeamAccounts.jsx';
import MerchantBilling from './BusinessBilling.jsx';
import './business-billing.css';
import LocationManager from './LocationManager.jsx';
import StoreForm from './StoreForm.jsx';
import {BusinessLanguageProvider,useBusinessLanguage,LanguageSwitcher} from './i18n.jsx';
import './i18n.css';
import './business-sidebar-account-fix.css';
import './login-actions.css';
import InlineError,{userMessage} from './InlineError.jsx';
import CampaignQRScanner from './CampaignQRScanner.jsx';
import {readVoucherPhoto,normalizeVoucherCode} from './campaignQR.js';
import {readPendingCheckout,savePendingCheckout,clearPendingCheckout} from './checkoutRecovery.js';
import {restoreBusinessSession,saveBusinessSession,restoreBusinessPage,saveBusinessPage,restoreAdminSession,saveAdminSession} from './authSession.js';

const API = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');
const money = (v,currency='RON') => `${(v/100).toFixed(2)} ${currency}`;
const navGroups=[
 ['Workspace',[['overview','Overview',LayoutDashboard],['stores','Locations',Store]]],
 ['Loyalty operations',[['loyalty','Loyalty programs',Gift],['claims','Verify purchases',ScanLine],['integrations','Checkout & discounts',Plug]]],
 ['Campaigns',[['campaigns','AI campaign studio',Sparkles],['promotions','Campaign Library',Sparkles],['customer-demo','Customer demo',Gift]]],
 ['Account',[['team','Team & security',ShieldCheck],['billing','Subscription & billing',ShieldCheck]]]
];
const nav=navGroups.flatMap(group=>group[1]);

async function request(path, token, method='GET', body, timeout) {
 let res;
 try {res=await fetch(`${API}${path}`,{method,...(timeout?{signal:AbortSignal.timeout(timeout)}:{}),headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},...(body===undefined?{}:{body:JSON.stringify(body)})});}
 catch {throw new Error(`Cannot connect to Business API. Check service health and network access.`)}
 const data=await res.json().catch(()=>({detail:'Unexpected response'}));
 if(res.status===401&&token&&(token===restoreBusinessSession()||token===restoreAdminSession()))window.dispatchEvent(new Event('pruvs-business-auth-expired'));
 if(!res.ok){
   const detail=data.detail;
   const error=new Error(typeof detail==='string'?detail:(detail?.message||'API failed'));
   error.status=res.status;error.code=detail?.code;error.detail=detail;error.blockers=detail?.blockers||[];
   throw error;
 }
 return data;
}
function Notice({msg,onDismiss}){
 const {t}=useBusinessLanguage();
 const ref=useRef(null);
 useEffect(()=>{if(msg?.error)ref.current?.focus?.({preventScroll:true});},[msg]);
 return msg&&<div ref={ref} tabIndex={-1} aria-live={msg.error?'assertive':'polite'} className={`notice ${msg.error?'error':''}`}>
  <span>{msg.error?<AlertCircle size={16}/>:<CircleCheck size={16}/>} {msg.error?t(userMessage(msg.text)):msg.text}</span>
  <button type="button" aria-label={msg.error?'Dismiss error':'Dismiss message'} onClick={onDismiss}><X size={15}/></button>
 </div>
}
function Field({label,children}){return <label className="field"><span>{label}</span>{children}</label>}
function Empty({title,detail}){return <div className="empty"><div className="empty-icon"><Gift size={26}/></div><b>{title}</b><p>{detail}</p></div>}
class BusinessErrorBoundary extends React.Component{
 constructor(props){super(props);this.state={failed:false};}
 static getDerivedStateFromError(){return {failed:true};}
 componentDidCatch(error){console.error('Pruvs Business UI failed to render',error);}
 render(){return this.state.failed?<main className="login-screen"><section className="login-card" role="alert"><h1>Business workspace could not load</h1><p>Your session is preserved. Reload the page to try again.</p><button className="btn primary" type="button" onClick={()=>window.location.reload()}>Reload workspace</button></section></main>:this.props.children;}
}
function Login({onLogin,admin=false,initialError=''}){
 const {t}=useBusinessLanguage();
 const [options,setOptions]=useState(null),[optionsError,setOptionsError]=useState(false);
 useEffect(()=>{if(admin)return;const controller=new AbortController();fetch(`${API}/v1/merchant/login-options`,{cache:'no-store',signal:controller.signal}).then(r=>{if(!r.ok)throw Error('Unavailable');return r.json()}).then(data=>{if(!controller.signal.aborted)setOptions({merchant_signup:data.merchant_signup===true,password_recovery:data.password_recovery===true})}).catch(()=>{if(!controller.signal.aborted)setOptionsError(true)});return ()=>controller.abort();},[]);
 const publicPage=name=>(location.pathname.startsWith('/business')?'/business/':'/')+name;
 const [email,setEmail]=useState(''),[password,setPassword]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(initialError),[health,setHealth]=useState('');
 async function checkApi(){setHealth('Checking API…');try{const r=await fetch(`${API}/health`,{signal:AbortSignal.timeout(5000)});if(!r.ok)throw Error('HTTP '+r.status);const d=await r.json();setHealth(`API connected: ${d.service} v${d.version}`)}catch{setHealth(`API not reachable. Check the Business service health.`)}}
 async function submit(e){e.preventDefault();setBusy(true);setError('');try{let r=await request(admin?'/v1/platform/admin/login':'/v1/merchant/login','', 'POST',{email,password});onLogin(r.access_token)}catch(ex){setError(ex.code==='MERCHANT_PENDING_APPROVAL'?t('Your merchant account is awaiting approval. Sign-in will be available after approval.'):ex.message)}finally{setBusy(false)}}
 return <div className="login-screen pruvs-business-2027"><div className="login-art"><div className="brand"><img className="brand-symbol pruvs-business-icon" src="/business/business-favicon.svg" alt="" aria-hidden="true"/><div>pruvs <span>business</span></div></div><div className="login-statement"><span className="eyebrow light">PRUVS BUSINESS · LOYALTY OPERATIONS</span><h1>Build relationships.<br/>Bring people back.</h1><p>Build loyalty, engage local customers and understand what brings them back.</p><div className="line-art">● ─────────── ● ─────────── ●</div></div><div className="art-footer">PRUVS BUSINESS · MERCHANT WORKSPACE</div></div><div className="login-side"><div className="pruvs-business-language-login"><LanguageSwitcher/></div><div className="pruvs-business-mobile-login-brand"><img src="/business/business-favicon.svg" alt=""/><span>Pruvs <b>Business</b></span></div><form className="login-card" onSubmit={submit}><span className="eyebrow">{t(admin?'PLATFORM ADMINISTRATION':'MERCHANT CONSOLE')}</span><h2>{t(admin?'Administrator sign in':'Welcome back')}</h2><p>{t(admin?'Use your separate platform administrator credentials.':'Log in to manage your merchant loyalty programs.')}</p><Field label={t('Email address')}><input autoComplete="username" type="email" required value={email} onChange={e=>setEmail(e.target.value)}/></Field><Field label={t('Password')}><input autoComplete="current-password" type="password" required value={password} onChange={e=>setPassword(e.target.value)}/></Field>{!admin&&options?.password_recovery&&<a className="pruvs-login-recovery" href={publicPage('merchant-reset.html')}>{t('Forgot your merchant password?')}</a>}{error&&<InlineError className="error-text" message={error} onDismiss={()=>setError('')}/>}<button className="btn primary full" disabled={busy}>{t(busy?'Signing in…':'Sign in')} <ArrowUpRight size={17}/></button><div className="security-note"><ShieldCheck size={15}/> {t(admin?'Secure platform administration · Authorized operators only':'Secure merchant access · Campaigns require approval')}</div>{!admin&&options?.merchant_signup&&<div className="pruvs-login-register"><p>{t('New to Pruvs Business?')}</p><a className="btn outline full pruvs-login-create" href={publicPage('merchant-enroll.html')}><Store size={17}/> {t('Create Business account')}</a><small>{t('Email verification and merchant approval are required.')}</small></div>}{optionsError&&<p role="status" className="diagnostic-note">{t('Account setup options are temporarily unavailable. Reload to try again.')}</p>}{options&&!options.merchant_signup&&!options.password_recovery&&<p className="diagnostic-note">{t('Online registration and password recovery are currently unavailable.')}</p>}<button type="button" className="btn outline full" onClick={checkApi}>{t('Check API connection')}</button>{health&&<div className="diagnostic-note">{health}</div>}<a className="pruvs-login-recovery" href={admin?"/business/":"/business-admin"}>{t(admin?'Back to merchant sign in':'Platform administrator sign in')}</a></form></div></div>
}
function AdminPortal(){
 const {t}=useBusinessLanguage();
 const [token,setToken]=useState(restoreAdminSession),[operator,setOperator]=useState(null),[error,setError]=useState('');
 function logout(){saveAdminSession('');setToken('');setOperator(null);}
 useEffect(()=>{
   if(!token)return;
   let current=true;
   const expired=()=>{if(current){setError('Authentication changed. Sign in again.');logout();}};
   window.addEventListener('pruvs-business-auth-expired',expired);
   request('/v1/platform/admin/me',token).then(profile=>{
     if(!current)return;
     if(profile.role!=='platform_admin'){setError('Platform administrator permission required.');logout();return;}
     setOperator(profile);
   }).catch(ex=>{if(current){setError(ex.message);logout();}});
   return()=>{current=false;window.removeEventListener('pruvs-business-auth-expired',expired);};
 },[token]);
 if(!token)return <Login key={error} admin initialError={error} onLogin={value=>{setError('');setToken(saveAdminSession(value));}}/>;
 if(!operator)return <div role="status" className="login-side">{t('Loading your workspace…')}</div>;
 return <AdminWorkspace token={token} operator={operator} onLogout={()=>{setError('');logout();}}/>;
}

function App(){
 const [token,setToken]=useState(restoreBusinessSession);
 const updateSession=value=>setToken(saveBusinessSession(value));
 if(!token)return <Login onLogin={updateSession}/>;
 return <MerchantSession key={token} token={token} updateSession={updateSession}/>;
}
function MerchantSession({token,updateSession}){
 const [setupLocation,setSetupLocation]=useState(''),[setupProgram,setSetupProgram]=useState('');
 const [setupFocus,setSetupFocus]=useState(false);
 const [selectedSetupProgram,setSelectedSetupProgram]=useState('');
 const {t,language}=useBusinessLanguage();
 const generation=useRef(0);
 const [failed,setFailed]=useState(false);
 const [page,setPage]=useState(restoreBusinessPage),[menu,setMenu]=useState(false),[me,setMe]=useState(null),[subscription,setSubscription]=useState(null),[stores,setStores]=useState([]),[programs,setPrograms]=useState([]),[claims,setClaims]=useState([]),[campaigns,setCampaigns]=useState([]),[promotions,setPromotions]=useState([]),[stats,setStats]=useState(null),[notice,setNotice]=useState(null),[modal,setModal]=useState(''),[busy,setBusy]=useState(false),[focusLocationId,setFocusLocationId]=useState(''),[focusProgramId,setFocusProgramId]=useState(''),[focusCampaignId,setFocusCampaignId]=useState('');
 const navigate=value=>setPage(saveBusinessPage(value));
 useEffect(()=>{if(page==='overview'&&token&&me)reload(token)},[page]);
 const inform=(text,error=false)=>setNotice({text,error});
 useEffect(()=>{
   if(!menu)return;
   const close=e=>{if(e.key==='Escape')setMenu(false)};
   document.addEventListener('keydown',close);
   return()=>document.removeEventListener('keydown',close);
 },[menu]);
 useEffect(()=>{
   const expire=()=>{updateSession('');setMe(null);setModal('');setNotice(null)};
   window.addEventListener('pruvs-business-auth-expired',expire);
   return()=>window.removeEventListener('pruvs-business-auth-expired',expire);
 },[]);
 async function reload(session=token){
  const id=++generation.current;
  setFailed(false);
  try{
    const profile=await request('/v1/merchant/me',session);
    if(id!==generation.current)return false;
    if(profile.role==='platform_admin'){updateSession('');window.location.assign('/business-admin');return false;}
    const paths=['stores','programs','claims','campaigns','overview','promotions'];
    const [b,c,d,e,f,g,plan]=await Promise.all([
      ...paths.map(path=>request('/v1/merchant/'+path,session)),
      profile.role==='owner'?request('/v1/merchant/billing',session).catch(()=>null):null
    ]);
    if(id!==generation.current)return false;
    setMe(profile);setSubscription(plan);
    setStores(b);setPrograms(c);setClaims(d);setCampaigns(e);setStats(f);setPromotions(g);
    return true;
  }catch(ex){
    if(id===generation.current)setFailed(true);
    return false;
  }
 }
 useEffect(()=>{reload(token);return ()=>{generation.current++;};},[token]);
 const retry=<div role="alert" className="panel"><p>{t('Workspace refresh failed. Check your connection and retry.')}</p>
   <button type="button" className="btn outline" onClick={()=>reload(token)}>{t('Retry')}</button>
   <button type="button" className="btn subtle" onClick={()=>updateSession('')}>{t('Sign out')}</button></div>;
 async function perform(path,body){setBusy(true);try{const r=await request(path,token,'POST',body);await reload();setModal('');inform(t('Saved successfully'));return r}catch(ex){inform(ex.message,true)}finally{setBusy(false)}}
 async function saveStore(details){
   setBusy(true);
   try{
     const created=await request('/v1/merchant/stores',token,'POST',details);
     await reload(token);
     setModal('');
     if(setupFocus){setSetupLocation(created.id);setSelectedSetupProgram('');setSetupFocus(false);navigate('overview')}
     inform(t(created.google_place_id?'Store and Google Maps listing connected.':'Location saved.'));
   }finally{setBusy(false)}
 }
 if(!me)return failed?retry:<div role="status" className="login-side">{t('Loading your workspace…')}</div>;
 if(me.role==='platform_admin')return null;
 const title=t(nav.find(n=>n[0]===page)?.[1]||'Overview');
 function openSetup(step,setup){
   if(!['owner','manager'].includes(me.role))return;
   setSetupLocation(setup.location?.id||'');
   if(step==='location'){if(setup.location){setFocusLocationId(setup.location.id);navigate('stores')}else{setSetupFocus(true);setModal('store')}return}
   if(step==='loyalty'){
     if(setup.program){setFocusProgramId(setup.program.id);navigate('loyalty')}
     else{setSetupFocus(true);setModal('program')}
     return
   }
   if(!setup.program||setup.program.status!=='published')return;
   setSetupProgram(setup.program.id);
   if(setup.campaign){setFocusCampaignId(setup.campaign.id);navigate('promotions')}
   else navigate('campaigns');
 }
 async function saveProgram(details){
   const result=await perform('/v1/merchant/programs',details);
   if(result&&setupFocus){setSetupFocus(false);setSelectedSetupProgram(result.id);setFocusProgramId(result.id);navigate('loyalty')}
 }
 return <div className="shell pruvs-business-2027"><aside className={`sidebar ${menu?'show':''}`}><div className="brand"><img className="brand-symbol pruvs-business-icon" src="/business/business-favicon.svg" alt="" aria-hidden="true"/><div>pruvs <span>business</span></div></div><div className="tenant"><span className="tenant-avatar">{(me?.merchant_name||'P').slice(0,1)}</span><div><b>{me?.merchant_name||'Merchant account'}</b><small>{t('Merchant workspace')}</small></div></div><nav aria-label={t('Merchant workspace navigation')}>{navGroups.map(([group,items])=><div className="pruvs-nav-group" key={group}><small>{t(group)}</small>{items.map(([id,label,Icon])=><button key={id} aria-current={page===id?'page':undefined} onClick={()=>{navigate(id);setMenu(false);setNotice(null)}} className={`nav-link ${page===id?'active':''}`}><Icon size={19}/><span>{t(label)}</span>{page===id&&<ChevronRight size={14}/>}</button>)}</div>)}</nav><div className="sidebar-foot"><div className="pilot-chip"><span className="dot"/> {t('Pilot environment')}</div><button className="nav-link logout" onClick={()=>{updateSession('');setMe(null);navigate('overview')}}><LogOut size={18}/> {t('Sign out')}</button><div className="foot-caption">Pruvs Business · v0.6.50</div></div></aside>{menu&&<button type="button" className="pruvs-business-nav-scrim" aria-label="Close navigation" onClick={()=>setMenu(false)}/>}
      <div className="main"><header className="topbar"><button className="hamburger" type="button" aria-label={t('Toggle workspace navigation')} aria-expanded={menu} onClick={()=>setMenu(!menu)}><Menu size={23}/></button><span className="pruvs-business-compact-brand"><img src="/business/business-favicon.svg" alt=""/><b>Business</b></span><div className="breadcrumb">{t("Workspace")} <ChevronRight size={15}/> <b>{title}</b></div><div className="top-right"><button type="button" className="env-label subscription-link" onClick={()=>navigate('billing')} title={t('Subscription options')}>{subscription?.plans?.find(x=>x.key===subscription?.plan)?.[language==='ro'?'name_ro':'name']||(me?.role==='owner'?t('Choose plan'):t('Subscription'))}<ArrowUpRight size={13}/></button><LanguageSwitcher/>{['owner','manager'].includes(me.role)&&<ReceiptPackageNotifications token={token} onOpen={()=>navigate('claims')}/>}<span className="user-circle">{(me?.email||'M')[0].toUpperCase()}</span></div></header><main className="content"><div className="page-head"><div><h1>{title}</h1><p>{t(page==='overview'?'Your loyalty business at a glance.':page==='integrations'?'Verify vouchers and record completed sales.':page==='customer-demo'?'Simulate what a customer will see in Pruvs. Local development only.':'Manage your merchant loyalty experience.')}</p></div>{page==='stores'&&<button className="btn primary" onClick={()=>setModal('store')}><Plus size={16}/> {t('Add location')}</button>}{page==='loyalty'&&<button className="btn primary" onClick={()=>setModal('program')}><Plus size={16}/> {t('New program')}</button>}</div><Notice msg={notice} onDismiss={()=>setNotice(null)}/>
 {failed&&retry}
 {page==='customer-demo'&&<CustomerDemo merchantToken={token} request={request} onClaims={()=>{navigate('claims');reload()}} onCheckout={()=>navigate('integrations')}/> }
 {page==='overview'&&<MerchantOverview
    merchantName={me?.merchant_name} stats={stats} stores={stores} programs={programs} claims={claims} promotions={promotions}
    canManage={['owner','manager'].includes(me.role)} selectedLocation={setupLocation} selectedProgram={selectedSetupProgram} onSelectLocation={id=>{setSetupLocation(id);setSelectedSetupProgram('')}} onSelectProgram={setSelectedSetupProgram} onSetupAction={openSetup}
    onNavigate={navigate} onAddStore={()=>setModal('store')} onAddProgram={()=>setModal('program')}/>}
 {page==='stores'&&<LocationManager stores={stores} programs={programs} campaigns={promotions} token={token} canManage={['owner','manager'].includes(me.role)} focusLocationId={focusLocationId} onFocusHandled={()=>setFocusLocationId('')} onOpenProgram={id=>{setFocusProgramId(id);navigate('loyalty')}} onOpenView={(view,_programId,campaignId,locationId)=>{if(campaignId)setFocusCampaignId(campaignId);if(locationId)setFocusLocationId(locationId);navigate(view||'loyalty')}} onChange={()=>reload(token)} onNotice={text=>inform(text)}/>}
 {page==='loyalty'&&<ProgramManager programs={programs} stores={stores} campaigns={promotions} token={token} canManage={['owner','manager'].includes(me?.role)} focusProgramId={focusProgramId} onFocusHandled={()=>setFocusProgramId('')} onOpenLocation={id=>{setFocusLocationId(id);navigate('stores')}} onOpenProgram={id=>{setFocusProgramId(id);navigate('loyalty')}} onOpenCampaign={id=>{setFocusCampaignId(id);navigate('promotions')}} onOpenView={(view,_programId,campaignId,locationId)=>{if(campaignId)setFocusCampaignId(campaignId);if(locationId)setFocusLocationId(locationId);navigate(view||'loyalty')}} onRefresh={()=>reload(token)} notify={inform} onAddStore={()=>setModal('store')} onCreateProgram={()=>setModal('program')} onVerifyPurchases={()=>navigate('claims')}/>}
  {page==='claims'&&<ReceiptInbox token={token} onChange={reload} onOpenLoyalty={()=>navigate('loyalty')}/>}

 {page==='campaigns'&&<PromotionConsole token={token} programs={programs} stores={stores} merchantName={me?.merchant_name} locale={language} mode="promotions" initialView="studio" initialProgramId={setupProgram} canManage={['owner','manager'].includes(me?.role)} onOpenLoyalty={()=>navigate('loyalty')}/>}
 {page==='promotions'&&<PromotionConsole token={token} programs={programs} stores={stores} merchantName={me?.merchant_name} locale={language} mode="promotions" initialView="library" canManage={['owner','manager'].includes(me?.role)} focusCampaignId={focusCampaignId} onCampaignFocusHandled={()=>setFocusCampaignId('')} onOpenLoyalty={()=>navigate('loyalty')}/>}
 
 {page==='billing'&&<MerchantBilling token={token} role={me.role}/>}
 {page==='team'&&<TeamAccounts token={token} api={request} currentEmail={me?.email}
   onPasswordChanged={()=>{updateSession('');setMe(null);inform('Password updated. Sign in with your new password.')}}/>}
 {page==='integrations'&&<><div className="integration-grid"><section className="panel pruvs-checkout-panel"><div className="row-between"><div className="row-icon"><ScanLine size={20}/></div><span className="pill good">{t('Checkout')}</span></div><h2>{t('Redeem a voucher')}</h2><RedemptionForm key={me.merchant_id+':'+me.staff_id} account={me} token={token} onSuccess={()=>{reload();inform(t('Discount recorded'))}} onError={x=>inform(x,true)}/></section><section className="panel"><div className="row-between"><div className="row-icon"><Plug size={20}/></div><span className="pill">{t('Not connected')}</span></div><h2>POS / SIBS</h2><p>{t('Apply the discount on your register. Pruvs does not send it to the POS.')}</p></section></div><PromotionConsole token={token} programs={programs} stores={stores} mode="pilot"/><ReconciliationPanel token={token}/></>}
 </main></div>{modal&&<div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget){setModal('');setSetupFocus(false)}}}><div className="modal"><div className="modal-head"><div><span className="eyebrow">{t('Merchant setup')}</span><h2>{t(modal==='store'?'Add store location':modal==='program'?'Create loyalty program':'Campaign Studio')}</h2></div><button className="icon-btn" onClick={()=>{setModal('');setSetupFocus(false)}}><X size={20}/></button></div>{modal==='store'&&<StoreForm busy={busy} token={token} onSave={saveStore} onOpenBilling={me.role==='owner'?()=>{setModal('');navigate('billing')}:undefined}/>}{modal==='program'&&<ProgramForm stores={stores.filter(s=>s.active&&!s.archived)} initialStoreId={setupFocus?setupLocation:''} busy={busy} onSave={saveProgram}/>}{modal==='campaign'&&<CampaignForm token={token} busy={busy} onSave={x=>perform('/v1/merchant/campaigns',x)} onError={x=>inform(x,true)}/>}</div></div>}</div>
}
function RedemptionForm({token,account,onSuccess,onError}){
 const {t}=useBusinessLanguage();
 const scanInput=useRef(null);
 const [scanner,setScanner]=useState(false),[scanBusy,setScanBusy]=useState(false),[scanError,setScanError]=useState(''),[scanNotice,setScanNotice]=useState('');
 const [code,setCode]=useState(''),[quote,setQuote]=useState(null),[loading,setLoading]=useState(false);
 const [saleRef,setSaleRef]=useState(''),[saleAmount,setSaleAmount]=useState(''),[purchaseAmountSource,setPurchaseAmountSource]=useState('');
 const [expired,setExpired]=useState(false);
 const [source,setSource]=useState('fiscal');
 const [pending,setPending]=useState(()=>readPendingCheckout(account));
 const [recovery,setRecovery]=useState(null),[recovering,setRecovering]=useState(false);
 const flight=useRef(false);
 async function recover(id=pending?.rewardId){
   if(!id||flight.current)return;
   flight.current=true;setRecovering(true);
   try{
     const result=await request('/v1/merchant/redemptions/status/'+encodeURIComponent(id),token,'GET',undefined,10000);
     if(result.reward_id!==id||!['redeemed','not_confirmed','needs_review'].includes(result.status))throw Error('Invalid recovery response');
     setRecovery(result);
     if(result.status==='redeemed'){
       clearPendingCheckout(account,undefined,id);setPending(null);setQuote(null);setCode('');setSaleRef('');setSaleAmount('');setPurchaseAmountSource('');
       onSuccess?.(result);
     }
   }catch{setRecovery({status:'unknown'});}
   finally{flight.current=false;setRecovering(false)}
 }
 useEffect(()=>{if(pending?.rewardId)recover(pending.rewardId);},[pending?.rewardId,token]);
 useEffect(()=>{
   if(!pending)return;
   const online=()=>recover(pending.rewardId);
   window.addEventListener('online',online);return()=>window.removeEventListener('online',online)
 },[pending?.rewardId,token]);
 const saleAmountMinor=readMinor(saleAmount);
 const saleAmountValid=saleAmountMinor!==null&&saleAmountMinor>=quote?.reward_minor;
 const checking=purchaseAmountSource==='checking';
 const canConfirm=quote&&!pending&&!expired&&!checking&&!loading&&!scanner&&!scanBusy&&saleRef.trim().length>=3&&saleAmountValid&&(source==='fiscal'||purchaseAmountSource==='loaded');
 useEffect(()=>{
   if(!quote)return;
   const check=()=>setExpired(!(Date.parse(quote.expires_at)>Date.now()));
   check();
   const timer=setTimeout(check,Math.max(0,Date.parse(quote.expires_at)-Date.now()+5));
   document.addEventListener('visibilitychange',check);
   return ()=>{clearTimeout(timer);document.removeEventListener('visibilitychange',check)};
 },[quote]);
 useEffect(()=>{
  const normalized=saleRef.trim().toUpperCase();
  if(source!=='purchase'||!quote?.program_id||!(/^[A-F0-9]{24}$/.test(normalized))){setPurchaseAmountSource('');return;}
  let cancelled=false;
  setPurchaseAmountSource('checking');
  const timer=setTimeout(async()=>{
   try{
    const result=await request('/v1/merchant/redemptions/purchase-preview',token,'POST',{code:quote.code,purchase_code:normalized});
    if(cancelled)return;
    if(result.currency!==quote.currency||result.program_id!==quote.program_id||!Number.isSafeInteger(result.amount_minor))throw Error(t('Check the sale amount and currency.'));
    setSaleAmount((result.amount_minor/100).toFixed(2));
    setPurchaseAmountSource('loaded');
   }catch(e){
    if(cancelled)return;
    setPurchaseAmountSource('invalid');
    setSaleAmount('');
   }
  },300);
  return()=>{cancelled=true;clearTimeout(timer)};
 },[saleRef,quote,token,source]);
 function acceptScan(value){
   const next=normalizeVoucherCode(value);
   if(!next){setScanError('This is not a Pruvs campaign reward QR. Scan the voucher from the customer wallet.');return;}
   setCode(next);setQuote(null);setSaleRef('');setSaleAmount('');setPurchaseAmountSource('');
   setScanError('');setScanNotice('Campaign code scanned. Verify it before applying the discount.');setScanner(false);
 }
 async function scanQr(file){
   if(!file||scanBusy||loading)return;
   setScanBusy(true);setScanError('');setScanNotice('');
   try{const value=await readVoucherPhoto(file);if(!value)throw Error('No campaign QR found. Keep the whole code in focus and try again.');acceptScan(value);}
   catch(e){setScanError(e.message||'Could not scan the campaign QR code.');}
   finally{setScanBusy(false);if(scanInput.current)scanInput.current.value='';}
 }
 async function lookup(){
   const verified=normalizeVoucherCode(code);
   if(!verified||loading||scanner||scanBusy||pending)return;
   setLoading(true);setQuote(null);try{
   const result=await request('/v1/merchant/redemptions/lookup',token,'POST',{code:verified});
   if(!(Date.parse(result.expires_at)>Date.now())||!result.currency||!Number.isSafeInteger(result.reward_minor))throw Error(t('Verify the voucher again.'));
   setExpired(false);setQuote({...result,code:verified});setSaleRef('');setSaleAmount('');setPurchaseAmountSource('');
 }catch(e){onError(e.message)}finally{setLoading(false)}}
 async function confirm(){
   if(!canConfirm||flight.current||quote.code!==normalizeVoucherCode(code))return;
   if(!(Date.parse(quote.expires_at)>Date.now())){setExpired(true);return;}
   const attempt={rewardId:quote.reward_id};
   if(!savePendingCheckout(account,attempt)){onError(t('Checkout recovery storage unavailable. Enable browser storage before confirming.'));return;}
   flight.current=true;setLoading(true);setRecovery(null);setPending(attempt);
   try{
     const result=await request('/v1/merchant/redemptions/confirm',token,'POST',{
       code:quote.code,reward_id:quote.reward_id,
       ...(source==='purchase'?{purchase_code:saleRef.trim().toUpperCase()}:{sale_reference:saleRef.trim()}),
       sale_amount_minor:saleAmountMinor
     },15000);
     if(result.status!=='redeemed'||result.reward_id!==attempt.rewardId)throw Error('Unexpected confirmation response');
     clearPendingCheckout(account,undefined,attempt.rewardId);setPending(null);
     setQuote(null);setCode('');setSaleRef('');setSaleAmount('');setPurchaseAmountSource('');
     onSuccess?.(result);
   }catch(e){
     // Even an HTTP error may arrive after commit via a proxy. Never auto-resubmit.
     setRecovery({status:'unknown'});
   }finally{
     flight.current=false;setLoading(false);
   }
   if(readPendingCheckout(account)?.rewardId===attempt.rewardId)await recover(attempt.rewardId);
 }
 return <div className="redeem-box">
  {pending&&<section className="panel" role="status">
    <strong>{t('Checkout recovery')}</strong>
    <p>{t(recovery?.status==='not_confirmed'?'No completed redemption is recorded yet. Do not apply the discount again. Verify the same sale before retrying.':recovery?.status==='needs_review'?'Voucher state needs reconciliation. Contact support before continuing.':'Confirmation outcome is unknown. Do not apply the discount again.')}</p>
    <button type="button" className="btn outline" disabled={recovering||loading} onClick={()=>recover()}>{t('Check confirmation status')}</button>
    {recovery?.status==='not_confirmed'&&<button type="button" className="btn outline" disabled={recovering||loading} onClick={()=>{
      if(!window.confirm(t('Continue only after checking the original sale. Do not apply the discount again.')))return;
      clearPendingCheckout(account,undefined,pending.rewardId);setPending(null);setRecovery(null);setQuote(null);setCode('');setSaleRef('');setSaleAmount('');setPurchaseAmountSource('');
    }}>{t('Return to voucher verification')}</button>}
  </section>}
  <fieldset disabled={!!pending||recovering} style={{border:0,padding:0,margin:0,minWidth:0}}>
  <div className="pruvs-checkout-step"><span>1</span><div><b>{t('Verify campaign code')}</b></div></div>
  <Field label={t("Campaign code")}><input placeholder="A1B2C3D4E5F6" value={code} disabled={loading||scanner||scanBusy} maxLength={64} onChange={e=>{setCode(e.target.value.toUpperCase());setQuote(null);setScanNotice('');setScanError('')}}/></Field>
  <div className="pruvs-code-actions"><button type="button" className="btn outline" disabled={loading||scanBusy||scanner||!normalizeVoucherCode(code)} onClick={lookup}>{t('Verify campaign code')}</button>
  <button type="button" className="btn outline" disabled={loading||scanBusy} onClick={()=>{setScanError('');setScanNotice('');setScanner(true)}}><ScanLine size={17}/>{t('Scan campaign QR')}</button></div>
  <button type="button" className="btn subtle" disabled={loading||scanBusy||scanner} onClick={()=>scanInput.current?.click()}>{t(scanBusy?'Reading QR…':'Scan from photo')}</button><input ref={scanInput} hidden type="file" accept="image/*" onChange={e=>scanQr(e.target.files?.[0])}/>
  {scanError&&<InlineError message={scanError} onDismiss={()=>setScanError('')}/>}
  {scanNotice&&<small role="status">{t(scanNotice)}</small>}
  {scanner&&<CampaignQRScanner onCode={acceptScan} onClose={()=>setScanner(false)} onPhoto={()=>{setScanner(false);scanInput.current?.click()}}/>}
  {quote&&expired&&<p role="alert">{t('Voucher expired. Ask the customer for a new QR.')}</p>}
  {quote&&!expired&&<form className="pruvs-redemption-confirm" onSubmit={e=>{e.preventDefault();confirm()}}>
    <div className="pruvs-checkout-step"><span>2</span><div><b>{t('Apply the discount at checkout')}</b></div></div>
    <div className="redeem-quote"><b>{quote.program_title}</b><strong>{money(quote.reward_minor,quote.currency)}</strong>
    <p>{t('Confirm only after the sale is complete.')}</p></div>
    <Field label={t('Sale reference type')}><select value={source} disabled={loading} onChange={e=>{setSource(e.target.value);setSaleRef('');setSaleAmount('');setPurchaseAmountSource('')}}>
       <option value="fiscal">{t('Manual fiscal receipt reference')}</option>
       <option value="purchase">{t('Verified Pruvs purchase code')}</option>
    </select></Field>
    <Field label={t(source==='purchase'?'Verified Pruvs purchase code':'Manual fiscal receipt reference')}><input required minLength={source==='purchase'?24:3} maxLength={source==='purchase'?24:120} placeholder={t(source==='purchase'?'24-character purchase code':'Enter fiscal receipt reference')} value={saleRef} disabled={loading} onChange={e=>{
      const next=e.target.value;
      setSaleAmount('');setPurchaseAmountSource(source==='purchase'&&/^[0-9A-F]{24}$/i.test(next.trim())?'checking':'');setSaleRef(next);
    }}/></Field>
    {source==='fiscal'&&<small>{t('Manually entered reference; not a verified Pruvs purchase code.')}</small>}
    {purchaseAmountSource==='invalid'&&<small role="alert">{t('Purchase code could not be verified. Check the code or choose a manual fiscal reference.')}</small>}
    {purchaseAmountSource==='checking'&&<small role="status">{t('Looking up purchase code…')}</small>}
    {purchaseAmountSource==='loaded'&&<small role="status">{t('Sale total loaded from the purchase code. Confirm it is the same sale.')}</small>}
    <Field label={t('Sale total before discount ({currency})',{currency:quote.currency})}><input type="number" min={(quote.reward_minor/100).toFixed(2)} step="0.01" required placeholder={t('Enter full sale total before applying the voucher')} max="100000" disabled={loading||checking||source==='purchase'} value={saleAmount} onChange={e=>{setSaleAmount(e.target.value);setPurchaseAmountSource('')}}/></Field>
    <div className="pruvs-discount-breakdown" aria-live="polite">
     <div><span>{t('Sale before discount')}</span><strong>{saleAmountMinor!==null?money(saleAmountMinor,quote.currency):t('Amount not entered')}</strong></div>
     <div><span>{t('Voucher discount')}</span><strong>−{money(quote.reward_minor,quote.currency)}</strong></div>
     <div className="pruvs-discount-breakdown-total"><span>{t('Customer pays')}</span><strong>{saleAmountValid?money(saleAmountMinor-quote.reward_minor,quote.currency):'—'}</strong></div>
    </div>
    {saleAmount&&!saleAmountValid&&<small role="alert">{t('Enter a total that covers the discount, up to 100,000 with at most two decimals.')}</small>}
    <small>{t('Pruvs records the discount only. It does not collect or verify payment.')}</small>
    <button type="submit" className="btn primary full" disabled={!canConfirm}>{t('Record completed sale')}</button>
   </form>}
  </fieldset>
 </div>;
}

function ReconciliationPanel({token}){
 const {t,language}=useBusinessLanguage();
 const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function load(){setBusy(true);setError('');try{setData(await request('/v1/merchant/redemptions/reconciliation',token))}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function download(){setBusy(true);setError('');try{
   const resp=await fetch((import.meta.env.VITE_API_BASE||'')+'/v1/merchant/redemptions/reconciliation.csv',{headers:{Authorization:'Bearer '+token}});
   if(!resp.ok)throw Error('Could not export the reconciliation report');
   const blob=await resp.blob();const url=URL.createObjectURL(blob);
   const a=document.createElement('a');a.href=url;a.download='pruvs-business-discount-reconciliation.csv';a.click();
   setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){setError(e.message)}finally{setBusy(false)}}
 return <section className="panel pruvs-reconciliation">
  <div className="panel-heading"><h2>{t('Discount reconciliation')}</h2><span>{t('MERCHANT-ATTESTED')}</span></div>
  <p className="helper">{t('Sale totals are reported by the merchant and are not independently verified by a POS or bank system.')}</p>
  <div className="pruvs-program-actions"><button className="btn outline" type="button" disabled={busy} onClick={load}>{t('Load transactions')}</button>
  <button className="btn primary" type="button" disabled={busy} onClick={download}>{t('Export CSV')}</button></div>
  {error&&<InlineError className="error-text" message={error} onDismiss={()=>setError('')}/>}
  {data&&<>{data.totals?.map(group=><p key={group.currency}>{t('All discounts')} · {group.count} · <strong>{money(group.discount_minor,group.currency)}</strong></p>)}
    <small>{t('Latest transactions shown: {count}. CSV includes up to 1,000.',{count:data.rows.length})}</small>
    <div className="pruvs-reconciliation-list">{data.rows.length?data.rows.map(r=><div className="pruvs-reconciliation-row" key={r.id}>
      <div className="pruvs-reconciliation-meta"><strong>{r.sale_reference_type==='verified_purchase_code'?t('Verified Pruvs purchase code'):r.sale_reference}</strong><small>{new Date(r.created_at).toLocaleString(language==='ro'?'ro-RO':'en-GB')} · {t('Receipt')} {r.source_receipt_ref?.slice(0,12)||t('Not linked')}</small></div>
      <div className="pruvs-reconciliation-amounts">
       <div><small>{t('Sale before discount')}</small><strong>{money(r.sale_amount_minor,r.currency)}</strong></div>
       <div><small>{t('Voucher discount')}</small><strong>−{money(r.discount_minor,r.currency)}</strong></div>
       <div className="pruvs-reconciliation-net"><small>{t('Customer paid')}</small><strong>{money(Math.max(0,r.sale_amount_minor-r.discount_minor),r.currency)}</strong></div>
      </div></div>):<p>{t('No confirmed discounts yet.')}</p>}</div>
  </>}
 </section>;
}
function ProgramForm({stores,onSave,busy,initialStoreId=''}){
 const {t}=useBusinessLanguage();
 const [store,setStore]=useState(stores.find(s=>s.id===initialStoreId)?.id||stores[0]?.id||''),[title,setTitle]=useState(''),[desc,setDesc]=useState('');
 const [stamps,setStamps]=useState(5),[minimum,setMinimum]=useState(30),[reward,setReward]=useState(20);
 return <form className="modal-body" onSubmit={event=>{
  event.preventDefault();
  onSave({store_id:store,title,description:desc,stamps_required:Number(stamps),
    min_purchase_minor:Math.round(Number(minimum)*100),reward_minor:Math.round(Number(reward)*100),currency:'RON'});
 }}>
  {!stores.length?<p className="error-text">{t('Create a store first to add a loyalty program.')}</p>:<>
   <Field label={t('Store location')}><select required value={store} onChange={e=>setStore(e.target.value)}>{stores.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
   <Field label={t('Program name')}><input value={title} required minLength={3} onChange={e=>setTitle(e.target.value)} placeholder={t('Lunch Rewards')}/></Field>
   <Field label={t('Customer description')}><textarea rows="2" value={desc} onChange={e=>setDesc(e.target.value)} placeholder={t('How the program works')}/></Field>
   <div className="form-row">
    <Field label={t('Qualifying receipts')}><input min="2" max="30" type="number" value={stamps} onChange={e=>setStamps(e.target.value)}/></Field>
    <Field label={t('Reward (RON)')}><input min="1" step="0.01" type="number" value={reward} onChange={e=>setReward(e.target.value)}/></Field>
   </div>
   <Field label={t('Minimum receipt spend (RON)')}><input min="0" step="0.01" type="number" value={minimum} onChange={e=>setMinimum(e.target.value)}/></Field>
   <button disabled={busy} className="btn primary full">{t(busy?'Saving…':'Save as draft')}</button>
  </>}
 </form>;
}
function CampaignForm({token,busy,onSave,onError}){const [goal,setGoal]=useState(''),[title,setTitle]=useState(''),[message,setMessage]=useState(''),[suggesting,setSuggesting]=useState(false);async function suggest(){setSuggesting(true);try{const r=await request('/v1/merchant/campaign-suggestions',token,'POST',{goal});setTitle(r.title);setMessage(r.message)}catch(ex){onError(ex.message)}finally{setSuggesting(false)}}return <form className="modal-body" onSubmit={e=>{e.preventDefault();onSave({goal,title,message})}}><Field label="Business objective"><textarea rows="2" required minLength={8} value={goal} onChange={e=>setGoal(e.target.value)} placeholder="Increase repeat visits on weekdays"/></Field><button className="btn outline full" disabled={suggesting||goal.length<8} type="button" onClick={suggest}><Sparkles size={16}/> {suggesting?'Generating…':'Generate starter suggestion'}</button><div className="info-banner small">This version uses a template generator, not a live AI model. All drafts require human approval.</div><Field label="Campaign title"><input required minLength={3} value={title} onChange={e=>setTitle(e.target.value)}/></Field><Field label="Customer message"><textarea rows="4" required minLength={5} value={message} onChange={e=>setMessage(e.target.value)}/></Field><button disabled={busy} className="btn primary full">{busy?'Saving…':'Save campaign draft'}</button></form>}

createRoot(document.getElementById('root')).render(<BusinessErrorBoundary><BusinessLanguageProvider>{/^\/business-admin\/?$/.test(window.location.pathname)?<AdminPortal/>:<App/>}</BusinessLanguageProvider></BusinessErrorBoundary>);
