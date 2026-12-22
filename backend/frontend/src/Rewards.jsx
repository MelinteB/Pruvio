import {Stamps} from './Pocket';
import React, {useEffect, useState} from 'react';
import {QRCodeSVG} from 'qrcode.react';
import {Link,useLocation,useNavigate} from 'react-router-dom';
import {Compass, Gift, MapPin, RefreshCcw, CheckCircle2, X, Search, WalletCards, ReceiptText, ChevronRight, Clock3, CircleCheck, TicketCheck} from 'lucide-react';
import {Title, Panel, Message, Spinner, useApp} from './common';
import {request, send, money} from './api';
import {t,getLanguage} from './i18n';
import './rewards.css';
import './rewards-v05.css';
import './rewards-package-v7162.css';
import './wallet-tabs.css';
import './rewards-vertical-feed.css';
import CampaignCarousel,{livePromotions} from './CampaignCarousel.jsx';
import CampaignCreative,{hasCampaignCreative} from './CampaignCreative.jsx';
import {Feature,homeMedia} from './PromotionsPreview.jsx';
import CustomerReceiptCode from './CustomerReceiptCode';

export function currentOffers(offers,now=Date.now()){
 return offers.filter(offer=>{
  if(offer.campaign_expires_at==null)return true;
  const expires=Date.parse(offer.campaign_expires_at);
  return Number.isFinite(expires)&&expires>now;
 });
}

export default function Rewards(){
  const {user}=useApp();
  // Unmount all account-owned in-memory state when a customer switches accounts.
  // API access remains session-authenticated and scoped server-side.
  return <AccountRewards key={String(user?.id??'anonymous')}/>;
}
function AccountRewards(){
  const {user}=useApp();
  const location=useLocation();
  const navigate=useNavigate();
  const promotedProgram=new URLSearchParams(location.search).get('program');
  const [status,setStatus]=useState(null);
  const [loadedOffers,setOffers]=useState([]);
  const [discoveryPage,setDiscoveryPage]=useState(null);
  const [offerClock,setOfferClock]=useState(()=>Date.now());
  const offers=currentOffers(loadedOffers,offerClock);
  const [promotions,setPromotions]=useState([]);
  const [claims,setClaims]=useState([]);
  const [selectedReceiptByProgram,setSelectedReceiptByProgram]=useState({});
  const [claimsState,setClaimsState]=useState('loading');
  const [wallet,setWallet]=useState({memberships:[], rewards:[]});
  const [memberships,setMemberships]=useState([]);
  const [membershipsState,setMembershipsState]=useState('loading');
  const [walletState,setWalletState]=useState('loading');
  const revision=React.useRef(0);
  const [receiptFailure,setReceiptFailure]=useState(false);
  const [campaignState,setCampaignState]=useState('loading');
  const [receipts,setReceipts]=useState([]);
  const [receiptQuery,setReceiptQuery]=useState(''),[receiptSearch,setReceiptSearch]=useState(''),[receiptOffset,setReceiptOffset]=useState(0);
  const [receiptSearchPage,setReceiptSearchPage]=useState(null),[receiptSearching,setReceiptSearching]=useState(false),[receiptSearchError,setReceiptSearchError]=useState(false);
  const receiptSearchRevision=React.useRef(0);
  async function findOlderReceipts(q=receiptQuery.trim(),offset=0){
    const id=++receiptSearchRevision.current;
    setReceiptSearching(true);setReceiptSearchError(false);
    try{
      const result=await request('/loyalty/receipts/search?q='+encodeURIComponent(q)+'&offset='+offset);
      if(!Array.isArray(result?.receipts)||!Number.isSafeInteger(result.count))throw Error('Invalid receipt search response');
      if(id!==receiptSearchRevision.current)return;
      setReceiptSearch(q);setReceiptOffset(offset);setReceiptSearchPage(result);
      setReceipts(current=>[...new Map([...current,...result.receipts].map(row=>[row.case_id,row])).values()]);
    }catch{if(id===receiptSearchRevision.current)setReceiptSearchError(true)}
    finally{if(id===receiptSearchRevision.current)setReceiptSearching(false)}
  }
  useEffect(()=>()=>{receiptSearchRevision.current++},[]);
  const [tab,setTab]=useState(()=>{
    if(typeof window==='undefined')return 'offers';
    const requested=new URLSearchParams(window.location.search).get('tab');
    if(['offers','wallet','voucher-purchases','receipts'].includes(requested))return requested;
    return window.location.hash.startsWith('#loyalty=')?'wallet':'offers';
  });
  const [walletTab,setWalletTab]=useState('joined');
  const [voucherPurchases,setVoucherPurchases]=useState(null);
  const [voucherPurchasesState,setVoucherPurchasesState]=useState('loading');
  const [voucherPage,setVoucherPage]=useState(0);
  const [voucherReload,setVoucherReload]=useState(0);
  useEffect(()=>{
    if(tab!=='voucher-purchases'||!status?.enabled)return;
    let active=true;
    setVoucherPurchasesState('loading');
    request('/loyalty/voucher-purchases?offset='+voucherPage).then(data=>{
      if(!Array.isArray(data?.rows)||!Array.isArray(data?.totals)||!Number.isSafeInteger(data.count)||data.count<0)throw Error('Invalid purchase response');
      if(active){setVoucherPurchases(data);setVoucherPurchasesState('ready');}
    }).catch(()=>{if(active)setVoucherPurchasesState('unavailable')});
    return()=>{active=false};
  },[tab,status?.enabled,voucherPage,voucherReload]);
  const [busy,setBusy]=useState('');
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const [coordinates,setCoordinates]=useState(null);
  const voucherRef=React.useRef(null);
  const [activeVoucher,setActiveVoucher]=useState(null);
  const [copyStatus,setCopyStatus]=useState('');
  useEffect(()=>{
    if(!activeVoucher)return;
    const dialog=voucherRef.current;
    if(!dialog||tab!=='wallet'){setActiveVoucher(null);return;}
    setCopyStatus('');
    if(dialog.showModal)dialog.showModal();
    else dialog.setAttribute('open','');
    const remaining=Date.parse(activeVoucher.expires_at)-Date.now();
    const timer=window.setTimeout(()=>setActiveVoucher(null),Math.min(2147483647,Math.max(0,remaining)));
    return ()=>{window.clearTimeout(timer);dialog.close?.();};
  },[activeVoucher,tab]);
  async function openVoucher(reward){
    const current=revision.current;
    setBusy(reward.id);setError('');setMessage('');
    try{
      const data=await send('/loyalty/rewards/'+reward.id+'/reserve');
      if(current!==revision.current)return;
      if(data?.reward_id!==reward.id||!data.code||!(Date.parse(data.expires_at)>Date.now())){
        setError(t('Voucher expired'));return;
      }
      setWallet(previous=>({...previous,rewards:previous.rewards.map(r=>r.id===reward.id
        ? {...r,status:'reserved',code:data.code,reserved_until:data.expires_at}:r)}));
      setActiveVoucher(data);
    }catch(e){if(current===revision.current)setError(e.message);}
    finally{setBusy('');}
  }
  const [cityOpen,setCityOpen]=useState(()=>location.state?.openMap===true),[cityQuery,setCityQuery]=useState(''),[cityFilter,setCityFilter]=useState('');
  const [mapProgram,setMapProgram]=useState('');
  const mapKey=(import.meta.env.VITE_GOOGLE_MAPS_EMBED_KEY||'').trim();

  useEffect(()=>{
    const pending=claims.some(claim=>claim.status==='pending');
    if(tab!=='wallet'||walletState!=='ready'||loading||busy||(!pending&&!activeVoucher))return;
    let active=true,inFlight=false;
    async function poll(){
      if(document.hidden||inFlight)return;
      if(activeVoucher&&Date.parse(activeVoucher.expires_at)<=Date.now()){setActiveVoucher(null);return;}
      inFlight=true;
      try{
        const [snapshot,history]=await Promise.allSettled([request('/loyalty/wallet'),pending?request('/loyalty/claims'):null]);
        if(!active)return;
        const w=snapshot.value;
        if(Array.isArray(w?.memberships)&&Array.isArray(w?.rewards)){
          setWallet(w);setMemberships(w.memberships);
          const current=w.rewards.find(r=>r.id===activeVoucher?.reward_id);
          if(activeVoucher&&(current?.status!=='reserved'||current.code!==activeVoucher.code)){
            setActiveVoucher(null);
            if(current?.status==='redeemed')setMessage(t('Redeemed'));
          }
          if(Array.isArray(history.value)){setClaims(history.value);setClaimsState('ready');}
        }
      }finally{inFlight=false;}
    }
    const timer=window.setInterval(poll,activeVoucher?10000:15000);
    document.addEventListener('visibilitychange',poll);
    return()=>{active=false;window.clearInterval(timer);document.removeEventListener('visibilitychange',poll)};
  },[tab,walletState,loading,busy,activeVoucher,claims.some(claim=>claim.status==='pending')]);

  async function refresh(locationOverride=coordinates, activeTab=tab, pageOffset=0, cityOverride=cityFilter){
    const current=++revision.current;
    receiptSearchRevision.current++;setReceiptSearchPage(null);setReceiptSearching(false);setReceiptSearchError(false);
    setError('');setLoading(true);setReceiptFailure(false);
    if(activeTab==='wallet'){setWalletState('loading');setClaimsState('loading');}
    if(activeTab==='offers'||activeTab==='receipts')setMembershipsState('loading');
    if(activeTab==='receipts')setClaimsState('loading');
    try{
      const s=await request('/loyalty/status');
      if(current!==revision.current)return;
      setStatus(s);
      if(!s.enabled){
        setOffers([]);setPromotions([]);setClaims([]);setWallet({memberships:[],rewards:[]});
        setMemberships([]);setMembershipsState('unavailable');setWalletState('unavailable');
        return;
      }
      // Voucher history is independent of the Wallet and campaign feeds.
      if(activeTab==='voucher-purchases')return;
      const qp=locationOverride ? '?latitude='+encodeURIComponent(locationOverride.latitude)+'&longitude='+encodeURIComponent(locationOverride.longitude)+'&radius_km=10' : '';
      const paged=activeTab==='offers'&&s.discovery_page_enabled===true;
      const pageQuery=new URLSearchParams({offset:String(pageOffset),city:cityOverride||'',program_id:promotedProgram||''});
      if(locationOverride){pageQuery.set('latitude',locationOverride.latitude);pageQuery.set('longitude',locationOverride.longitude)}
      const walletView=activeTab==='wallet';
      const needsReceipts=activeTab!=='offers';
      const canReadClaims=needsReceipts&&(s.receipt_v06_enabled||s.customer_codes_v12_enabled||s.claims_read_enabled);
      // One status gate, then independent reads. An old tab cannot publish a later response.
      const [account,programs,media,saved,history]=await Promise.allSettled([
        request(walletView?'/loyalty/wallet':'/loyalty/memberships'),
        paged?request('/loyalty/discovery-page?'+pageQuery):request('/loyalty/offers'+(activeTab==='offers'?qp:'')),paged?null:request('/loyalty/promotions'),
        needsReceipts?request('/loyalty/receipts'):null,
        canReadClaims?request('/loyalty/claims'):null
      ]);
      if(current!==revision.current)return;
      const snapshot=account.value;
      const known=Array.isArray(snapshot?.memberships);
      setMemberships(known?snapshot.memberships:[]);
      setMembershipsState(known?'ready':'unavailable');
      if(paged){
        const result=programs.value;
        if(!Array.isArray(result?.offers)||!Array.isArray(result?.promotions)||!Number.isSafeInteger(result.count)){
          setOffers([]);setPromotions([]);setDiscoveryPage(null);setCampaignState('unavailable');
          throw programs.reason||Error(t('Campaign feed temporarily unavailable.'));
        }
        setOffers(result.offers);setPromotions(result.promotions);setDiscoveryPage({offset:pageOffset,count:result.count,next:result.next_offset});setCampaignState('ready');
      }else{
        setDiscoveryPage(null);
        setOffers(Array.isArray(programs.value)?programs.value:[]);
        setPromotions(Array.isArray(media.value)?media.value:[]);
        setCampaignState(Array.isArray(media.value)?'ready':'unavailable');
      }
      if(needsReceipts){
        const valid=Array.isArray(saved.value?.receipts);
        setReceipts(valid?saved.value.receipts:[]);setReceiptFailure(!valid);
        setClaims(Array.isArray(history.value)?history.value:[]);
        setClaimsState(!canReadClaims?'disabled':Array.isArray(history.value)?'ready':'unavailable');
      }
      if(walletView){
        if(!known||!Array.isArray(snapshot.rewards)){
          setWalletState('unavailable');throw account.reason||Error(t('Retry Wallet'));
        }
        setWallet(snapshot);setWalletState('ready');
      }
      if(activeTab==='offers'&&programs.status==='rejected')throw programs.reason;
    }catch(e){
      if(current!==revision.current)return;
      if(activeTab==='receipts')setReceiptFailure(true);
      setError(e?.status===429
        ? 'Rewards requests are temporarily limited. Please retry later.'
        : e?.status===503
          ? 'The Rewards service cannot load this information right now. Your memberships have not been confirmed as empty; please retry when service maintenance is complete.'
          : e?.message||'Could not load Rewards.');
    }finally{if(current===revision.current)setLoading(false);}
  }
  useEffect(()=>{refresh(null,tab);return ()=>{revision.current++;};},[tab]);
  useEffect(()=>{
    if(loading||!status?.enabled||tab==='receipts'||tab==='voucher-purchases'||(tab==='wallet'&&walletTab!=='joined'))return;
    let active=true,inFlight=false;
    const qp=coordinates?'?latitude='+encodeURIComponent(coordinates.latitude)+'&longitude='+encodeURIComponent(coordinates.longitude)+'&radius_km=10':'';
    async function poll(){
      setOfferClock(Date.now());
      if(document.hidden||inFlight)return;
      inFlight=true;
      try{
        if(tab==='offers'&&status.discovery_page_enabled){
          const query=new URLSearchParams({offset:String(discoveryPage?.offset||0),city:cityFilter||'',program_id:promotedProgram||''});
          if(coordinates){query.set('latitude',coordinates.latitude);query.set('longitude',coordinates.longitude)}
          const page=await request('/loyalty/discovery-page?'+query);
          if(!Array.isArray(page?.offers)||!Array.isArray(page?.promotions)||!Number.isSafeInteger(page.count))throw Error('Invalid feed');
          if(active){setOffers(page.offers);setPromotions(page.promotions);setDiscoveryPage({offset:discoveryPage?.offset||0,count:page.count,next:page.next_offset});setCampaignState('ready')}
        }else{
          const [o,pr]=await Promise.all([request('/loyalty/offers'+qp),request('/loyalty/promotions')]);
          if(active){setOffers(Array.isArray(o)?o:[]);setPromotions(Array.isArray(pr)?pr:[]);setCampaignState('ready');}
        }
      }catch{if(active&&tab==='offers'&&status.discovery_page_enabled){setOffers([]);setPromotions([]);setCampaignState('unavailable')}}
      finally{inFlight=false;}
    }
    const timer=window.setInterval(poll,15000);
    window.addEventListener('focus',poll);document.addEventListener('visibilitychange',poll);
    const tick=window.setInterval(()=>setOfferClock(Date.now()),1000);
    return()=>{active=false;window.clearInterval(timer);window.clearInterval(tick);window.removeEventListener('focus',poll);document.removeEventListener('visibilitychange',poll);};
  },[coordinates,tab,walletTab,loading,status?.enabled,status?.discovery_page_enabled,discoveryPage?.offset,cityFilter,promotedProgram]);
  useEffect(()=>{
    const requested=new URLSearchParams(location.search).get('tab');
    if(['offers','wallet','voucher-purchases','receipts'].includes(requested)&&requested!==tab)setTab(requested);
  },[location.search]);

  function selectView(next){
    if(next==='wallet'&&tab!=='wallet')setWalletTab('joined');
    if(next==='voucher-purchases'&&tab!==next){setVoucherPage(0);setVoucherPurchasesState('loading');}
    setTab(next);
    const params=new URLSearchParams(location.search);
    if(next==='offers')params.delete('tab');else params.set('tab',next);
    const search=params.toString();
    navigate({pathname:location.pathname,search:search?'?'+search:''},{replace:true});
  }

  function nearMe(){
    setError('');setMessage('');
    if(!navigator.geolocation){setCityOpen(true);return;}
    const current=revision.current;
    navigator.geolocation.getCurrentPosition(pos=>{
      if(current!==revision.current)return;
      const where={latitude:pos.coords.latitude,longitude:pos.coords.longitude};
      setCityFilter('');setCoordinates(where);refresh(where,'offers',0,'');
    },()=>{if(current===revision.current)setCityOpen(true);},
    {enableHighAccuracy:false,timeout:9000,maximumAge:60000});
  }
  function browseCity(event){
    event.preventDefault();
    const city=cityQuery.trim();
    if(city.length<2)return;
    setCityFilter(city);setCoordinates(null);setTab('offers');setCityOpen(false);
    refresh(null,'offers',0,city);
  }
  async function perform(key,fn,success){
    setBusy(key);setError('');setMessage('');
    const current=revision.current;
    try{const result=await fn();if(current===revision.current){setMessage(success(result));await refresh();}}
    catch(e){if(current===revision.current)setError(e.message);}finally{setBusy('');}
  }
  // A reserved card must become renewable even when the checkout dialog is closed.
  useEffect(()=>{
    if(tab!=='wallet'||walletTab!=='available')return;
    const deadlines=wallet.rewards.filter(r=>r.status==='reserved').map(r=>Date.parse(r.reserved_until)).filter(d=>d>Date.now());
    if(!deadlines.length)return;
    const timer=setTimeout(()=>setOfferClock(Date.now()),Math.min(2147483647,Math.min(...deadlines)-Date.now()+10));
    return ()=>clearTimeout(timer);
  },[tab,walletTab,wallet,offerClock]);
  const joined=new Set(memberships.map(m=>m.program_id));
  const canJoin=membershipsState==='ready';
  // City search filters published Pruvs merchants by their registered store address.
  // It does not claim that Google Maps businesses are registered with Pruvs.
  const cityKey=value=>String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  const cityMatches=(text,city)=>cityKey(text).includes(cityKey(city));
  const shownOffers=(cityFilter&&!status?.discovery_page_enabled?offers.filter(o=>cityMatches(o.store?.address,cityFilter)||cityMatches(o.store?.name,cityFilter)||cityMatches(o.merchant_name,cityFilter)):offers)
    .slice().sort((a,b)=>Number(b.program.id===promotedProgram)-Number(a.program.id===promotedProgram));
  const areaPreviewOffers=offers.filter(o=>!cityQuery.trim()||cityMatches(o.store?.address,cityQuery.trim())||cityMatches(o.store?.name,cityQuery.trim())||cityMatches(o.merchant_name,cityQuery.trim()));
  const mappedOffer=areaPreviewOffers.find(o=>o.program.id===mapProgram)||areaPreviewOffers[0];
  const byProgram=new Map(offers.map(o=>[o.program.id,o]));
  const activePromotions=livePromotions(promotions);
  const activePromotionByProgram=new Map();
  // The public feed is newest first. City and wallet show one preview per program.
  for(const promotion of activePromotions){
    if(!activePromotionByProgram.has(promotion.program_id))activePromotionByProgram.set(promotion.program_id,promotion);
  }
  const shownProgramIds=new Set(shownOffers.map(o=>o.program.id));
  const featuredPromotions=activePromotions.filter(p=>shownProgramIds.has(p.program_id))
    .sort((a,b)=>Number(b.program_id===promotedProgram)-Number(a.program_id===promotedProgram));
  const featuredPrograms=new Set(featuredPromotions.map(p=>p.program_id));
  const remainingOffers=shownOffers.filter(o=>!featuredPrograms.has(o.program.id));
  // Business is the authority for merchant eligibility. Old Business versions
  // without this flag fail closed for receipt claims, not for program discovery.
  const eligibleReceiptOffers=offers.filter(o=>o.receipt_pilot_allowed===true);
  const earnedPrograms=eligibleReceiptOffers.filter(o=>joined.has(o.program.id)).map(o=>{
    const active=activePromotionByProgram.get(o.program.id);
    return active?{...o, promotionHeadline:active.headline}:o;
  });
  const availableVouchers=(wallet.rewards||[]).filter(r=>['available','reserved'].includes(r.status));

  return <>
    <Title kind={['wallet','voucher-purchases'].includes(tab)?"wallet":tab==="receipts"?"receipts":"rewards"} eyebrow={t("PRUVS REWARDS")} title={t(tab==='wallet'?'My loyalty wallet':tab==='voucher-purchases'?'Voucher purchases':tab==='receipts'?'Saved receipts':'Discover local loyalty programs')}>
    </Title>
    <div className="pruvs-rewards-workspace rewards-three-views">
    <nav className="pruvs-rewards-view-nav" aria-label={t("Rewards views")}>
      <span className="pruvs-rewards-view-nav-title">{t('Your rewards')}</span>
      {[
        ['offers',Compass,'Discover','Find local loyalty programs'],
        ['wallet',WalletCards,'My wallet','Track progress and rewards'],
        ['voucher-purchases',CircleCheck,'Voucher purchases','Review voucher savings'],
      ].map(([key,Icon,label,description])=><button type="button" key={key} aria-label={t(label)} aria-current={tab===key?'page':undefined} className={tab===key?'selected':''} onClick={()=>selectView(key)}>
        <Icon size={19}/><span><strong>{t(label)}</strong></span><ChevronRight size={15}/>
      </button>)}
    </nav>
    <section className="pruvs-rewards-view">
    {error&&<Message error={error}/>} {message&&<Message>{message}</Message>}
    {loading&&<Spinner/>}
    {!loading&&receiptFailure&&(tab==='receipts'||(tab==='wallet'&&walletTab==='joined'))&&
      <button type="button" onClick={()=>refresh()}><RefreshCcw size={16}/> {t('Saved receipts')} · {t('Retry')}</button>}
    {!loading&&status?.enabled&&(tab==='receipts'||(tab==='wallet'&&walletTab==='joined'))&&<details className="ledger">
      <summary>{t('Find older receipts')}</summary>
      <form className="row wrap" onSubmit={e=>{e.preventDefault();findOlderReceipts()}}>
        <input aria-label={t('Search saved receipts')} placeholder={t('Merchant name or receipt number')} maxLength={120} value={receiptQuery} onChange={e=>setReceiptQuery(e.target.value)}/>
        <button type="submit" disabled={receiptSearching}>{t('Search')}</button>
      </form>
      {receiptSearchError&&<p role="alert">{t('Receipt search is temporarily unavailable.')}</p>}
      {receiptSearching&&<p role="status">{t('Loading…')}</p>}
      {!receiptSearching&&!receiptSearchError&&receiptSearchPage&&<>
        {receiptSearchPage.receipts.map(row=><div className="rewards-wallet-row" key={row.case_id}><span>{row.merchant_name} · #{row.case_id}</span><Link to={'/receipt/'+row.case_id}>{t('View receipt')}</Link></div>)}
        {!receiptSearchPage.receipts.length&&<p>{t('No matching receipts')}</p>}
        <div className="row wrap"><button type="button" disabled={receiptOffset===0} onClick={()=>findOlderReceipts(receiptSearch,Math.max(0,receiptOffset-20))}>{t('Previous')}</button>
          <small>{receiptSearchPage.count?receiptOffset+1:0}–{receiptOffset+receiptSearchPage.receipts.length} / {receiptSearchPage.count}</small>
          <button type="button" disabled={receiptSearchPage.next_offset==null} onClick={()=>findOlderReceipts(receiptSearch,receiptSearchPage.next_offset)}>{t('Next')}</button></div>
        {tab==='wallet'&&<small>{t('Matching receipts are added to the receipt selection in your joined campaigns.')}</small>}
      </>}
    </details>}
    {status && !status.enabled && <Panel title={t("Loyalty pilot not enabled")}>
      <p>{t("Rewards will appear when the Pruvs-to-Business connection is enabled by the operator. Your existing receipts are unchanged.")}</p>
    </Panel>}
    {!loading && status?.enabled && tab==='offers' && <>
      {membershipsState!=='ready'&&<Panel title={t("Membership status unavailable")}>
        <p>{t("We could not verify which programs you have already joined. Joining is temporarily disabled to avoid accidental duplicate actions.")}</p>
        <button type="button" onClick={()=>refresh(null,'offers')}><RefreshCcw size={16}/> {t("Retry membership check")}</button>
      </Panel>}
      {campaignState==='unavailable'&&<p role="status" className="pruvs-v7152-partial-warning"> {t(status?.discovery_page_enabled?'Campaign feed temporarily unavailable.':'Featured campaigns are currently unavailable. Published loyalty programs are still available below.')} </p>}
      <div className="row wrap rewards-actions"><button type="button" onClick={nearMe} disabled={!!busy}><MapPin size={17}/> {t("Offers near me")}</button><button type="button" onClick={()=>setCityOpen(true)} disabled={!!busy}><Search size={17}/> {t("Search area on map")}</button><button type="button" onClick={()=>{setCityFilter('');setCoordinates(null);refresh(null,'offers',0,'');}} disabled={!!busy}><Compass size={17}/> {t("All offers")}</button><button type="button" onClick={()=>refresh()} disabled={!!busy}><RefreshCcw size={17}/> {t("Refresh")}</button></div>
      {cityFilter&&<p className="pruvs-v7150-city-status">{t("Showing Pruvs merchant programs matching")} <strong>{cityFilter}</strong>. <button type="button" onClick={()=>setCityOpen(true)}>{t("Change city")}</button></p>}
      {promotedProgram&&remainingOffers.some(o=>o.program.id===promotedProgram)&&<p role="status" className="pruvs-v7152-partial-warning">{t("Your selected loyalty program is listed first below. Join it to start earning merchant-approved rewards.")}</p>}
      {featuredPromotions.length>0&&<section className="rewards-featured">
        <h2>{t('Featured merchant promotions')}</h2>
        <RewardWidgets key={promotedProgram||'discover'} campaigns={featuredPromotions} byProgram={byProgram}
          joined={joined} busy={busy} canJoin={canJoin} perform={perform}/>
      </section>}
      <div className="rewards-cards">{remainingOffers.map(o=><Panel key={o.program.id} className="rewards-card"><div className="rewards-icon"><Gift size={22}/></div><small className="muted">{o.merchant_name} · {o.store.name}</small>
        {activePromotionByProgram.has(o.program.id)&&hasCampaignCreative(activePromotionByProgram.get(o.program.id))&&
          <CampaignCreative promotion={activePromotionByProgram.get(o.program.id)} compact/>}
        <h2>{o.program.title}</h2><p>{o.program.description}</p><p><strong>{o.program.stamps_required} {t("qualifying receipts")}</strong> {t("to earn")} {money(o.program.reward_minor/100,o.program.currency)}</p>
        {o.distance_km!=null && <small>{o.distance_km} {t("km away")}</small>}
        <button type="button" className="primary" disabled={!!busy || !canJoin || joined.has(o.program.id)} onClick={()=>perform(o.program.id,()=>send('/loyalty/programs/'+o.program.id+'/join'),()=> 'Joined '+o.program.title+'.')}>{joined.has(o.program.id)?<><CheckCircle2 size={16}/> {t("Joined")}</>:busy===o.program.id?'Joining…':'Join loyalty program'}</button>
      </Panel>)}
      </div>
      {discoveryPage&&<div className="row wrap"><button type="button" disabled={!discoveryPage.offset||!!busy} onClick={()=>refresh(coordinates,'offers',Math.max(0,discoveryPage.offset-12))}>{t('Previous')}</button><small>{discoveryPage.count?Math.min(discoveryPage.offset+1,discoveryPage.count):0}–{Math.min(discoveryPage.offset+offers.length,discoveryPage.count)} / {discoveryPage.count}</small><button type="button" disabled={discoveryPage.next==null||!!busy} onClick={()=>refresh(coordinates,'offers',discoveryPage.next)}>{t('Next')}</button></div>}
      {!remainingOffers.length&&!featuredPromotions.length&&!error&&campaignState!=='unavailable'&&<Panel><p>{cityFilter?'No published Pruvs loyalty programs match this city. Try another city or choose All offers.':'No published merchant programs are available yet. Once merchants publish programs, they will appear here.'}</p></Panel>}
    </>}
    {!loading && status?.enabled && tab==='wallet' && walletState!=='ready' &&
      <Panel title={t("Wallet temporarily unavailable")}>
        <p>{t("We could not retrieve your saved loyalty memberships or rewards. This is not confirmation that they were deleted.")}</p>
        <button type="button" onClick={()=>refresh(null,'wallet')}><RefreshCcw size={16}/> {t("Retry Wallet")}</button>
      </Panel>}
    {!loading && status?.enabled && tab==='wallet' && walletState==='ready' && <>
      <nav className="wallet-category-tabs" aria-label={t('Wallet categories')}>
        {[
          ['joined',Gift,'Joined campaigns',(wallet.memberships||[]).length],
          ['available',TicketCheck,'Available vouchers',availableVouchers.length]
        ].map(([id,Icon,label,count])=><button type="button" key={id} aria-current={walletTab===id?'page':undefined} onClick={()=>setWalletTab(id)}><Icon size={18}/><span>{t(label)}</span>{count!=null&&<small>{count}</small>}</button>)}
      </nav>
      {walletTab==='available'&&<Panel title={t("Available vouchers")}>
        {availableVouchers.length?<div className="pruvs-rewards-cards">{availableVouchers.map(r=>{
          const program=byProgram.get(r.program_id)?.program;
          const amount=r.reward_minor??program?.reward_minor;
          const currency=r.currency||program?.currency;
          const reservedUntil=Date.parse(r.reserved_until||'');
          const voucherExpired=r.status==='reserved'&&(!r.code||!Number.isFinite(reservedUntil)||reservedUntil<=Date.now());
          const state=voucherExpired?'Voucher expired':r.status==='available'?'Ready to use':r.status==='reserved'?'Voucher active':r.status==='redeemed'?'Redeemed':r.status==='forfeited'?'Forfeited':r.status;
          return <article className="pruvs-reward-card" data-state={voucherExpired?"expired":r.status} key={r.id+'-'+state}>
            <span className={'pruvs-reward-card-icon '+(r.status==='available'||(r.status==='reserved'&&!voucherExpired)?'ready':'')}><TicketCheck size={21}/></span>
            <div className="pruvs-reward-card-main"><span className="pruvs-rewards-kicker">{r.merchant_name||byProgram.get(r.program_id)?.merchant_name||t('MERCHANT REWARD')}</span>
              <h3>{r.program_title||program?.title||t('Your loyalty reward')}</h3>
              {!voucherExpired&&['available','reserved'].includes(r.status)&&Number.isSafeInteger(amount)&&currency&&<div className="blue-ticket" aria-hidden="true"><span className="cutout ticket"/><b>{money(amount/100,currency)}</b></div>}
              <strong className="pruvs-reward-value">{Number.isSafeInteger(amount)&&currency?money(amount/100,currency)+' '+t('discount'):t('Reward unlocked')}</strong>
              <span className={'pruvs-rewards-status '+(r.status==='available'||(r.status==='reserved'&&!voucherExpired)?'active':'muted')}><CircleCheck size={13}/>{t(state)}</span>
              <details className="voucher-info"><summary>{t("Voucher details")}</summary><p>{voucherExpired?t('This voucher expired. Generate a fresh checkout QR before paying.'):r.status==='available'?t('Show the checkout QR to the merchant before you pay.'):r.status==='reserved'?t('Present this voucher before it expires; the merchant confirms it after the sale.'):r.status==='redeemed'?t('This reward has been used.'):t('This reward is no longer available.')}</p></details>
              {r.status==='reserved'&&!voucherExpired&&<small>{t('Expires')} {new Date(reservedUntil).toLocaleString(document.documentElement.lang||undefined)}</small>}
            </div>
            {(r.status==='available'||voucherExpired)&&<button type="button" className="primary" disabled={!!busy} onClick={()=>openVoucher(r)}>{busy===r.id?t('Preparing…'):voucherExpired?t('Generate new checkout QR'):t('Show checkout QR')}</button>}
            {r.status==='reserved'&&!voucherExpired&&r.code&&<button type="button" className="secondary" onClick={()=>setActiveVoucher({reward_id:r.id,code:r.code,expires_at:r.reserved_until,program_id:r.program_id})}>{t('Open voucher')}</button>}
          </article>;
        })}</div>:<div className="pruvs-rewards-empty"><span><Gift size={24}/></span><div><strong>{t('No rewards unlocked yet')}</strong><p>{t('Merchant-approved purchases move your progress forward. Your reward will appear here as soon as you earn it.')}</p><button type="button" className="secondary" onClick={()=>selectView('offers')}>{t('Explore loyalty programs')} <ChevronRight size={15}/></button></div></div>}
      </Panel>}
      {walletTab==='joined'&&<Panel title={t("Loyalty progress")}>
        {wallet.memberships?.length ? wallet.memberships.map(m=>{
          const p=byProgram.get(m.program_id)?.program;
          const linked=claims.filter(c=>c.program_id===m.program_id);
          const pending=linked.filter(c=>c.status==='pending');
          const target=m.stamps_required||p?.stamps_required||1;
          const remaining=Math.max(0,target-(m.stamps||0)-pending.length);
          const offer=earnedPrograms.find(o=>o.program.id===m.program_id);
          // A submitted receipt is never selectable for another campaign,
          // including when a claim was rejected or the enrollment was left.
          const unused=receipts.filter(r=>!claims.some(c=>c.receipt_ref===r.receipt_ref));
          const selected=selectedReceiptByProgram[m.program_id];
          const rewardCount=(wallet.rewards||[]).filter(r=>r.program_id===m.program_id && ['available','reserved'].includes(r.status)).length;
          const newChoices=remaining>0&&rewardCount===0?unused.map(receipt=>({claim:null,receipt})):[];
          const verificationChoices=newChoices;
          const choice=verificationChoices.find(x=>String(x.receipt.case_id)===String(selected))||verificationChoices[0];
          const receipt=choice?.receipt;
          const packageComplete=pending.length>0&&pending.length+(m.stamps||0)>=target;
          const collected=Math.min(target,pending.length+(m.stamps||0));
          return <div className="pruvs-package-program" key={m.program_id}>
            <div className="pruvs-rewards-membership-head pruvs-v7151-membership">
              <div className="pruvs-rewards-membership-title"><span className="pruvs-rewards-kicker">{t('LOYALTY PROGRAM')}</span><strong>{m.title||p?.title||t('Loyalty program')}</strong>
                <small>{offer?.merchant_name||offer?.store?.name||p?.store_name||''}{offer?.store?.name&&offer.store.name!==offer.merchant_name?' · '+offer.store.name:''}</small>
              </div>
              <span className={'pruvs-rewards-status '+(m.status==='published'&&p?'active':'paused')}>{packageComplete?t('Under review'):m.status==='published'&&p?t('Active'):t('Unavailable')}</span>
              <button type="button" className="secondary" disabled={!!busy || claimsState==='unavailable'}
                onClick={()=>{
                  const warning=getLanguage()==='ro'?
                    'Părăsești programul '+(m.title||'')+'?\n\nBonurile asociate nu vor mai putea fi folosite în nicio campanie, chiar dacă te înscrii din nou.\n'+
                    'Vei pierde toate ștampilele ('+(m.stamps||0)+'), bonurile în așteptare ('+pending.length+') și recompensele nefolosite ('+rewardCount+').\n'+
                    'Bonurile originale rămân salvate în contul tău.\n\nContinui?':
                    'Leave '+(m.title||'this program')+'?\n\n'+
                    'This is permanent for the linked receipts: they cannot be reused in this or any other campaign, even if you join again.\n'+
                    'You will lose '+(m.stamps||0)+' stamps, '+pending.length+' pending receipts and '+rewardCount+' unused rewards.\n'+
                    'Saved receipt originals remain in your Pruvs account.\n\nContinue?';
                  if(window.confirm(warning))
                    perform('leave-'+m.program_id,()=>send('/loyalty/programs/'+m.program_id+'/leave',{confirm_forfeit:true}),()=>getLanguage()==='ro'?'Ai părăsit programul. Bonurile asociate nu pot fi refolosite.':'You left '+(m.title||'the program')+'. Its linked receipts cannot be reused.');
                }}>{t("Leave program")}</button>
            </div>
            {rewardCount>0&&<div className="pruvs-package-ready">
              <TicketCheck size={20} aria-hidden="true"/> {t('Reward ready — redeem it before earning more receipts.')}
              <button type="button" className="secondary" onClick={()=>setWalletTab('available')}>{t('View available vouchers')}</button>
            </div>}
            {rewardCount===0&&claimsState!=='unavailable'&&<>
            <div className="pruvs-rewards-progress-card">
              <div className="pruvs-rewards-progress-label"><strong>{collected} <small>{t('of')}</small> {target}</strong><span>{t('receipts collected')}</span></div>
              <Stamps target={target} approved={Number(m.stamps)||0} pending={pending.length} review={packageComplete}/>
              <progress max={target} value={collected} aria-label={t('Receipt collection progress')}/>
              <p>{packageComplete?t('Your complete receipt package is under merchant review. Your voucher QR becomes available after approval.'):pending.length>0?t('Receipts are being collected. Review starts when the required number is reached.'):remaining>0?t('Add')+' '+remaining+' '+t(remaining===1?'more verified receipt to unlock your reward.':'more verified receipts to unlock your reward.'):t('You reached the purchase goal. Check Available vouchers.')}</p>
            </div>
            </>}
            {(rewardCount===0||linked.length>0||claimsState==='unavailable')&&<section className="pruvs-package-receipts" aria-label={t('Receipts for')+' '+(m.title||t('Loyalty program'))}>
              <div className="pruvs-package-head"><strong>{t("Receipts linked to this campaign")}</strong>
                {rewardCount===0&&claimsState==='ready'&&<small>{pending.length} {t("awaiting package review ·")} {remaining} {t(remaining===1?'receipt slot remaining':'receipt slots remaining')}</small>}
              </div>
              {rewardCount===0&&!offer&&<p className="muted">{t("This campaign is not currently accepting purchase verification.")}</p>}
              {rewardCount===0&&offer&&!status?.receipt_v06_enabled&&<p className="muted">{t("Campaign purchase verification is not enabled for this account in the current environment.")}</p>}
              {claimsState==='unavailable'&&<p role="status">{t("Receipt status could not be loaded. Receipt submission is unavailable until verification is restored.")}</p>}
              {claimsState==='ready'&&<>
                {linked.length>0?<ol className="pruvs-package-list">
                  {linked.map((c,i)=>{
                    const original=receipts.find(r=>r.receipt_ref===c.receipt_ref);
                    return <li key={c.claim_id+'-'+c.status}><span className="claim-mark" aria-hidden="true">{c.status==='approved'?<CircleCheck/>:c.status==='pending'?<Clock3/>:c.status==='rejected'?<X/>:<ReceiptText/>}</span>
                      <div><strong>{t("Receipt")} {i+1}</strong>
                        <small>{original?.merchant_name||t('Previously linked receipt')} · {money(c.amount_minor/100,p?.currency||'RON')}</small>
                        <small className={'pruvs-package-status '+c.status}>{t(c.status==='pending'?'Awaiting package review':c.status==='approved'?'Merchant verified':c.status==='cancelled'?'Forfeited on leaving':c.status==='rejected'?'Rejected':c.status)}</small>
                        {c.status==='rejected'&&c.rejection_reason&&<small role="status">{c.rejection_reason}</small>}
                        {original&&<Link to={'/receipt/'+original.case_id}>{t("View saved receipt")}</Link>}
                      </div>
                    </li>;
                  })}
                </ol>:rewardCount===0&&<p className="muted">{t("No receipts linked yet. Add one saved receipt per required purchase.")}</p>}
                {verificationChoices.length>0&&offer&&status?.receipt_v06_enabled&&
                  <div className="pruvs-package-add">
                    <strong>{t("Add a receipt to this campaign")}</strong>
                    <small>{t("Choose a saved receipt. The merchant reviews all required receipts together before issuing your voucher.")}</small>
                    <label>{t("Purchase receipt")} <select value={receipt?.case_id||''} onChange={e=>setSelectedReceiptByProgram(v=>({...v,[m.program_id]:e.target.value}))}>
                        {verificationChoices.map(({receipt:r,claim})=><option key={(claim?'pending-':'new-')+r.case_id} value={r.case_id}>{claim?'Awaiting verification':'New purchase'} · {r.merchant_name||'Receipt'} · {money(r.receipt_total,r.currency||'RON')} · #{r.case_id}</option>)}
                      </select>
                    </label><CustomerReceiptCode key={'campaign-'+m.program_id+'-'+receipt.case_id}
                      caseId={receipt.case_id} userId={user?.id} storageMode={receipt.storage_mode}
                      programs={[offer]} existingClaim={choice?.claim} onFinished={()=>refresh(null,'wallet')}/>
                  </div>}
                {!receiptFailure&&!verificationChoices.length&&remaining>0&&rewardCount===0&&<Link to="/upload">{t("Scan a receipt to continue this campaign")}</Link>}
                {m.status!=='published'&&<p className="muted">{t("Program paused. Existing receipt records remain linked; new QR submissions require an active program.")}</p>}
              </>}
            </section>}
          </div>;
        }):<p>{t("No programs joined yet. Start in Discover.")}</p>}
      </Panel>}
       {activeVoucher&&<dialog ref={voucherRef} className="pruvs-v7151-voucher"
          aria-label={t("Merchant checkout voucher")} onCancel={()=>setActiveVoucher(null)}>
          <h2>{t("Your reward is ready")}</h2><p>{t("Present this QR to the merchant. The discount is recorded only after the completed sale is confirmed in Pruvs Business.")}</p>
          <QRCodeSVG size={240} marginSize={4} bgColor="#ffffff" fgColor="#000000" level="M" value={activeVoucher.code} title={t("One-time voucher QR code")} />
          <strong>{activeVoucher.code}</strong><small>{t("Expires")} {new Date(activeVoucher.expires_at).toLocaleString(document.documentElement.lang||undefined)}</small>
          <button type="button" onClick={async()=>{
            try{await navigator.clipboard.writeText(activeVoucher.code);setCopyStatus('Code copied')}
            catch{setCopyStatus('Select the code to copy it manually')}
          }}>{t("Copy code")}</button>
          {copyStatus&&<span role="status">{t(copyStatus)}</span>}
          <button type="button" className="secondary" onClick={()=>{setActiveVoucher(null);refresh(null,'wallet')}}>{t("Close and refresh")}</button>
         </dialog>}
    </>}
      {!loading&&status?.enabled&&tab==='voucher-purchases'&&<Panel>
        <p className="muted">{t('Purchases completed using vouchers from participating Pruvs Business merchants.')}</p>
        {voucherPurchasesState==='loading'?<p role="status">{t('Loading…')}</p>:
         voucherPurchasesState==='unavailable'?<><p role="status">{t('Voucher savings are temporarily unavailable. Your purchase records have not been deleted.')}</p><button type="button" className="secondary" onClick={()=>setVoucherReload(n=>n+1)}>{t('Retry')}</button></>:
         <>
         <div className="wallet-savings-summary">
           <span>{t('Total saved')}</span>
           {voucherPurchases.totals.length?voucherPurchases.totals.map(total=><div className="wallet-savings-currency" key={total.currency}>
             <strong>{money(total.discount_minor/100,total.currency)}</strong>
             <small>{t('Original purchase value')}: {money(total.sale_amount_minor/100,total.currency)} · {t('Customer paid')}: {money((total.sale_amount_minor-total.discount_minor)/100,total.currency)}</small>
           </div>):<strong>{money(0,'RON')}</strong>}
           <small>{voucherPurchases.count} {t('confirmed voucher purchases')}</small>
         </div>
         {voucherPurchases.rows.length?voucherPurchases.rows.map(item=><div className="wallet-voucher-purchase" key={item.id}>
           <div className="wallet-voucher-purchase-head">
             <span className="wallet-voucher-icon"><CircleCheck size={19}/></span>
             <div><strong>{item.program_store_name||item.merchant_name||t('MERCHANT REWARD')}</strong>
             <small>{new Date(item.created_at).toLocaleDateString(document.documentElement.lang||undefined)}{item.program_title?' · '+item.program_title:''}</small></div>
             <strong className="wallet-purchase-saving">−{money(item.discount_minor/100,item.currency)}</strong>
           </div>
           <details><summary>{t('Purchase details')}</summary>
             <small>{t('Sale before discount')}: {money(item.sale_amount_minor/100,item.currency)}</small>
             <small>{t('Customer paid')}: {money((item.sale_amount_minor-item.discount_minor)/100,item.currency)}</small>
             {item.program_store_name&&<small>{t('Registered program location')}: {item.program_store_name}{item.program_store_address?' · '+item.program_store_address:''}</small>}
             <small>{t('Actual checkout location not recorded')}</small>
             <small>{t('Merchant sale')}: {item.sale_reference_type==='verified_purchase_code'?t('Verified Pruvs purchase code'):item.sale_reference}</small>
             <small>{t('Merchant confirmed')}</small>
           </details>
         </div>):<p>{t('No redeemed discounts yet.')}</p>}
         {(voucherPage>0||voucherPurchases.next_offset!=null)&&<div className="wallet-voucher-pages">
           <button type="button" className="secondary" disabled={voucherPage===0} onClick={()=>setVoucherPage(n=>Math.max(0,n-50))}>{t('Previous')}</button>
           <small>{voucherPage+1}–{voucherPage+voucherPurchases.rows.length} / {voucherPurchases.count}</small>
           <button type="button" className="secondary" disabled={voucherPurchases.next_offset==null} onClick={()=>setVoucherPage(voucherPurchases.next_offset)}>{t('Next')}</button>
         </div>}
         <small className="muted">{t('Savings reflect merchant-confirmed discounts, not independent POS or bank verification.')}</small>
         </>}
       </Panel>}

    {!loading && status?.enabled && tab==='receipts' && <Panel title={t("Saved receipts")}>
      <p className="muted">{t("Review your scans here. Loyalty progress and purchase verification are managed from the joined campaign in My wallet.")}</p>
      {receipts.map(r=><div className="rewards-wallet-row" key={r.case_id}>
        <div><strong>{r.merchant_name||'Saved receipt'}</strong><small>{money(r.receipt_total,r.currency||'RON')}</small></div>
        <Link to={'/receipt/'+r.case_id}>{t("View receipt")}</Link>
        <button type="button" className="secondary" onClick={()=>selectView('wallet')}>{t("My wallet")}</button>
      </div>)}
      {!receiptFailure&&!receipts.length&&<Link to="/upload">{t("Scan your first receipt")}</Link>}
    </Panel>}
    </section>
    </div>
    {cityOpen&&<div className="pruvs-v7150-city-overlay" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setCityOpen(false)}}>
      <section role="dialog" aria-modal="true" aria-label={t("Find Pruvs merchants by city")} className="pruvs-v7150-city-dialog">
        <header><div><small>{t("PRUVS · LOCAL REWARDS")}</small><h2>{t("Explore another city")}</h2></div><button type="button" aria-label={t("Close city search")} onClick={()=>setCityOpen(false)}><X size={20}/></button></header>
        <p>{t("Location unavailable? Search for a city instead. Results include registered Pruvs merchants with published loyalty programs.")}</p>
        <form onSubmit={browseCity} className="pruvs-v7150-city-form"><label htmlFor="pruvs-city-query">{t("City name")}</label><input id="pruvs-city-query" autoFocus value={cityQuery} maxLength={80} placeholder={t("e.g. Bucharest, Cluj-Napoca")} onChange={e=>setCityQuery(e.target.value)}/><button className="primary" type="submit" disabled={cityQuery.trim().length<2}><Search size={16}/> {t("Find offers")}</button></form>
        {cityQuery.trim().length>=2&&<div className="pruvs-v7150-map-box">
          {mapKey?<iframe title={'Google Maps — '+(mappedOffer?.store?.name||cityQuery)} loading="lazy" referrerPolicy="strict-origin-when-cross-origin" src={'https://www.google.com/maps/embed/v1/place?key='+encodeURIComponent(mapKey)+'&q='+encodeURIComponent(mappedOffer?mappedOffer.store.latitude+','+mappedOffer.store.longitude:cityQuery)} />:<div className="pruvs-v7150-map-fallback"><MapPin size={26}/><strong>{t("Map preview requires a Google Maps Embed API key")}</strong><small>{t("Area search and merchant map links remain available without device location.")}</small></div>}
          {status?.discovery_page_enabled&&<small>{t('Map previews the current page. Search a city to browse matching offers.')}</small>}
          {areaPreviewOffers.length>0&&<div className="pruvs-v7166-map-offers" aria-label={t("Rewards in selected area")}>{areaPreviewOffers.map(o=><button type="button" key={o.program.id} className={mappedOffer?.program.id===o.program.id?'selected':''} onClick={()=>setMapProgram(o.program.id)}><MapPin size={16}/><span><strong>{o.program.title}</strong><small>{o.store.name} · {o.store.address}</small></span></button>)}</div>}
          {mappedOffer&&<a href={'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(mappedOffer.store.latitude+','+mappedOffer.store.longitude)} target="_blank" rel="noopener noreferrer">{t("Open")} {mappedOffer.store.name} {t("in Google Maps")}</a>}
          {!mappedOffer&&<a href={'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(cityQuery)} target="_blank" rel="noopener noreferrer">{t("Open")} {cityQuery} {t("in Google Maps")}</a>}
        </div>}
      </section>
    </div>}
  </>;
}


function PilotReceiptClaim({caseId,programs,onSuccess}){
  const [program,setProgram]=useState(''),[code,setCode]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
  if(!programs.length)return null;
  const chosen=program||programs[0].program.id;
  return <form className="rewards-claim-form" onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');try{const r=await send('/loyalty/receipts/'+caseId+'/claim',{program_id:chosen,code:code.trim().toUpperCase()});onSuccess(r.message||'Receipt sent for merchant review.');setCode('')}catch(ex){setError(ex.message)}finally{setBusy(false)}}}>
    <label>{t("Program")}<select value={chosen} onChange={e=>setProgram(e.target.value)}>{programs.map(o=><option key={o.program.id} value={o.program.id}>{o.program.title}</option>)}</select></label>
    <label>{t("Purchase code from merchant")}<input value={code} pattern="[A-Fa-f0-9]{24}" minLength={24} maxLength={24} required onChange={e=>setCode(e.target.value)} placeholder={t("24-character code")}/></label>
    <button disabled={busy||code.trim().length!==24} type="submit">{busy?'Submitting…':'Request merchant verification'}</button>
    {error&&<Message error={error}/>}
  </form>;
}

function RewardWidgets({campaigns,byProgram,joined,busy,canJoin,perform}){
  const region=React.useRef(null);
  const expanded=React.useRef(new Set());
  const [reading,setReading]=useState(false);
  const trackDetails=React.useCallback((open,id)=>{
    if(open)expanded.current.add(id);else expanded.current.delete(id);
    setReading(expanded.current.size>0);
  },[]);
  function inspect(campaign){
    const cards=region.current.querySelectorAll('[data-campaign-id]');
    const card=Array.from(cards).find(node=>node.dataset.campaignId===String(campaign.id));
    const details=card?.querySelector('details');
    if(details){details.open=true;details.querySelector('summary')?.focus()}
  }
  return <div ref={region} className="home-dashboard-v2 reward-widgets">
    <div className="home-stories" data-tools="open">
      <CampaignCarousel campaigns={campaigns} spotlight freeze={reading||!!busy}
        label={t('Featured merchant promotions')}
        home={{assets:p=>homeMedia(p).assets,open:inspect,close:()=>{},toggle:()=>{}}}
        renderCampaign={p=>{
          const offer=byProgram.get(p.program_id);
          const member=joined.has(p.program_id);
          const description=offer?.program.description;
          return <Feature campaign={p} onRead={trackDetails} details={<>
            {p.program_title&&p.program_title!==p.headline&&<strong>{p.program_title}</strong>}
            {description&&description!==p.message&&<p>{description}</p>}
            {offer?.distance_km!=null&&<p>{offer.distance_km} {t('km away')}</p>}
            {p.expires_at&&<p>{getLanguage()==='ro'?'Expiră la':'Ends'} {new Date(p.expires_at).toLocaleDateString(getLanguage()==='ro'?'ro-RO':'en-GB')}</p>}
          </>} action={<button type="button" className="program-link" disabled={!!busy||!canJoin||member}
            onClick={()=>perform(p.program_id,()=>send('/loyalty/programs/'+p.program_id+'/join'),()=> 'Joined '+p.program_title+'.')}>
            {member?<><CheckCircle2 size={16}/> {t('Joined')}</>:t(busy===p.program_id?'Joining…':'Join promoted program')}
          </button>}/>;
        }}/>
    </div>
  </div>;
}
