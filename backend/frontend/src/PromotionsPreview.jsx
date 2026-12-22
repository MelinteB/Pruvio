import React,{useEffect,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {MapPin,Map,LocateFixed,Compass,Wallet,Search,X,ArrowUpRight,ChevronRight,ChevronDown,ReceiptText} from 'lucide-react';
import {request} from './api';
import {t} from './i18n';
import './promotions-preview.css';
import CampaignCarousel,{livePromotions,HOME_PHOTO_MS} from './CampaignCarousel.jsx';
import CampaignGallery,{campaignMediaAssets} from './CampaignGallery.jsx';
import './campaign-creative-v7162.css';
import OfferLocation from './OfferLocation.jsx';
/** Shows explicitly published, not-expired Business promotions; the parent gates this UI. */
export default function PromotionsPreview(){
  const navigate=useNavigate();
  const [toolsOpen,setToolsOpen]=useState(false);
  const [items,setItems]=useState([]);
  const [state,setState]=useState('loading');
  const [firstMediaReady,setFirstMediaReady]=useState(false);
  const requestVersion=useRef(0);
  const lastRefresh=useRef(0);
  async function refresh(){
    lastRefresh.current=Date.now();
    const version=++requestVersion.current;
    try{
      const data=await request('/loyalty/promotions?surface=home');
      if(!Array.isArray(data))throw new Error('Invalid promotion response');
      if(version!==requestVersion.current)return;
      setItems(livePromotions(data,{homeWidgets:true}));setState('ready');
    }catch{
      // Service failure is not proof that merchants have no published campaigns.
      if(version===requestVersion.current){setItems([]);setState('unavailable');}
    }
  }
  useEffect(()=>{
    refresh();
    // Refresh visibility whenever customers return to Core. Unpublished
    // campaigns disappear without requiring a hard browser reload.
    const onFocus=()=>{if(!document.hidden&&Date.now()-lastRefresh.current>=30000)refresh()};
    const timer=window.setInterval(onFocus,30000);
    window.addEventListener('focus',onFocus);
    document.addEventListener('visibilitychange',onFocus);
    return()=>{
      requestVersion.current++;window.clearInterval(timer);
      window.removeEventListener('focus',onFocus);
      document.removeEventListener('visibilitychange',onFocus);
    };
  },[]);
  const [query,setQuery]=useState('');
  const [browsing,setBrowsing]=useState(false);
  const [chosen,setChosen]=useState(null);
  const [reading,setReading]=useState(false);
  const expanded=useRef(new Set());
  const trackDetails=React.useCallback((open,id)=>{
    if(open)expanded.current.add(id);else expanded.current.delete(id);
    setReading(expanded.current.size>0);
  },[]);
  const [nearby,setNearby]=useState(null);
  const [locating,setLocating]=useState(false);
  const [notice,setNotice]=useState('');
  const search=useRef(null);
  const region=useRef(null);
  useEffect(()=>{if(browsing)search.current?.focus()},[browsing]);
  useEffect(()=>{
    const next=Math.min(...items.map(p=>Date.parse(p.expires_at)).filter(Number.isFinite));
    if(!Number.isFinite(next))return;
    const timeout=setTimeout(()=>setItems(current=>livePromotions(current,{homeWidgets:true})),Math.min(2147483647,Math.max(0,next-Date.now()+10)));
    return ()=>clearTimeout(timeout);
  },[items]);
  function locate(){
    if(nearby){setNearby(null);setNotice('');return}
    const unavailable=()=>{setLocating(false);setNotice('Location unavailable. Search by city instead.');setBrowsing(true)};
    if(!navigator.geolocation){unavailable();return}
    setLocating(true);setNotice('');
    navigator.geolocation.getCurrentPosition(({coords})=>{
      setLocating(false);
      if(!items.some(hasCoordinates)){unavailable();return}
      setNearby({latitude:coords.latitude,longitude:coords.longitude});
      setBrowsing(true);
    },unavailable,{timeout:9000,maximumAge:60000});
  }
  const matches=items.filter(p=>normalize([p.merchant_name,p.store_name,p.store_address,p.headline,p.message].join(' ')).includes(normalize(query)));
  if(nearby)matches.sort((a,b)=>distance(a,nearby)-distance(b,nearby));
  if(state==='unavailable')return <section className="home-unavailable" role="status">
    <p>{t('Merchant campaigns are temporarily unavailable. Your rewards and receipts are unaffected.')}</p>
    <button type="button" onClick={refresh}>{t('Retry campaigns')}</button>
  </section>;
  if(state==='loading')return <span className="home-campaign-loading" role="status" aria-label={t('Loading…')}><span aria-hidden="true" className="cutout ticket paper-placeholder"/></span>;
  if(!items.length)return null;
  return <section ref={region} className="home-discovery home-stories" data-tools={toolsOpen||reading||browsing?'open':'closed'} data-campaign-phase={firstMediaReady?"ready":"loading"} aria-label={t('Featured campaigns')}>
    <header className="home-campaign-heading sr-pocket"><h2>{t('Featured campaigns')}</h2></header>
    <CampaignCarousel key={chosen?.key||'featured'} campaigns={items} spotlight freeze={reading||browsing||toolsOpen}
      home={{
        assets:p=>homeMedia(p).assets,
        open:p=>navigate('/rewards?program='+encodeURIComponent(p.program_id)),
        toggle:()=>setToolsOpen(value=>!value),
        close:()=>setToolsOpen(false)
      }}
      initialCampaignId={chosen?.id} label={t('Merchant loyalty promotions')}
      renderCampaign={p=><Feature campaign={p} onRead={trackDetails} onReady={()=>setFirstMediaReady(true)}/>}/>
    <nav className="discovery-nav" aria-label={t('Browse campaigns')}>
      <button type="button" aria-label={t('Browse campaigns')} aria-expanded={browsing} onClick={()=>setBrowsing(!browsing)}><Search size={18}/>{t('Browse')}</button>
      <button type="button" disabled={locating} aria-pressed={Boolean(nearby)} onClick={locate}><LocateFixed size={18}/>{t(locating?'Locating…':'Near me')}</button>
      <Link to="/rewards" state={{openMap:true}}><Map size={18}/>{t('Map')}</Link>
      <Link to="/rewards?tab=wallet"><Wallet size={18}/>{t('Wallet')}</Link>
      <Link to="/rewards"><Compass size={18}/>{t("Explore rewards")}</Link>
    </nav>
    {browsing&&<div className="campaign-browser">
      <div className="campaign-search">
        <input ref={search} type="search" value={query} onChange={e=>setQuery(e.target.value)}
          aria-label={t('Merchant, campaign or city')} placeholder={t('Merchant, campaign or city')}
          onKeyDown={e=>{if(e.key==='Escape'){setBrowsing(false);region.current.querySelector('nav button').focus()}}}/>
        <button type="button" aria-label={t('Close')} onClick={()=>{setBrowsing(false);region.current.querySelector('nav button').focus()}}><X size={20}/></button>
      </div>
      {notice&&<p role="status">{t(notice)}</p>}
      <div className="campaign-results">
        {matches.map(p=><button type="button" key={p.id} onClick={()=>{
          setToolsOpen(false);setChosen(prev=>({id:p.id,key:(prev?.key||0)+1}));setBrowsing(false);setReading(false);
          requestAnimationFrame(()=>region.current?.querySelector('.program-link')?.focus());
        }}>
          <span><small>{p.store_name||p.merchant_name}{nearby&&hasCoordinates(p)&&' · '+distance(p,nearby).toFixed(1)+' km'}</small>
          <strong>{p.headline}</strong></span><ChevronRight size={18}/>
        </button>)}
      </div>
      {!matches.length&&<p role="status">{t('No matching campaigns')}</p>}
    </div>}
  </section>;
}

function normalize(text){
  return String(text??'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
}
function hasCoordinates(p){
  return [p.store_latitude,p.store_longitude].every(n=>n!=null&&String(n).trim()&&Number.isFinite(Number(n)));
}
function distance(p,origin){
  if(!hasCoordinates(p))return Infinity;
  const rad=Math.PI/180;
  const a=Math.sin((p.store_latitude-origin.latitude)*rad/2)**2+
    Math.cos(origin.latitude*rad)*Math.cos(p.store_latitude*rad)*Math.sin((p.store_longitude-origin.longitude)*rad/2)**2;
  return 12742*Math.asin(Math.sqrt(Math.min(1,a)));
}
// Resolve first-party paths before applying the gallery's HTTPS allowlist.
function homeAsset(asset){
  if(!asset||typeof asset.media_url!=='string')return null;
  let url=asset.media_url.trim();
  if(/^\/[^/\\]/.test(url))url=new URL(url,window.location.origin).href;
  if(!/^https:\/\//i.test(url))return null;
  const type=String(asset.media_type||'').split(';')[0].trim().toLowerCase();
  return {...asset,media_url:url,media_type:type==='image/jpg'?'image/jpeg':type};
}

export function homeMedia(p){
  const primary=homeAsset(p);
  const gallery=Array.isArray(p.gallery)?p.gallery.map(homeAsset).filter(Boolean):[];
  const assets=campaignMediaAssets(primary,gallery);
  // A distinct cover can still work when all gallery files are unavailable.
  const cover=campaignMediaAssets(primary,[])[0];
  return {assets,cover:assets.some(a=>a.media_url===cover?.media_url)?null:cover};
}

export function Feature(props){
  const {assets,cover}=homeMedia(props.campaign);
  const signature=JSON.stringify([...assets,cover].map(a=>[a?.media_url,a?.media_type]));
  return <HomeOffer key={signature} {...props} assets={assets} cover={cover}/>;
}

function HomeOffer({campaign:p,onRead,onReady,assets,cover}){
  const [broken,setBroken]=useState([]);
  const [ready,setReady]=useState(false);
  const [logoBroken,setLogoBroken]=useState(false);
  useEffect(()=>setLogoBroken(false),[p.merchant_logo_url]);
  const media=assets.filter(a=>!broken.includes(a.media_url));
  if(!media.length&&cover&&!broken.includes(cover.media_url))media.push(cover);
  const notify=useRef(onReady);notify.current=onReady;
  useEffect(()=>()=>onRead(false,p.id),[onRead,p.id]);
  useEffect(()=>{
    if(ready||!media.length)notify.current?.();
  },[ready,media.length]);
  // Gallery slides replace the media node. Keep the ticket visible until
  // the new slide has pixels, even if a previous slide was already ready.
  const art=useRef(null);
  useEffect(()=>{
    const root=art.current;
    let active,timer;
    function settled(event){if(event.target===active)clearTimeout(timer)}
    root.addEventListener('load',settled,true);
    root.addEventListener('loadeddata',settled,true);
    function observeSlide(){
      const node=root.querySelector('img,video');
      if(node===active)return;
      active=node;
      clearTimeout(timer);
      if(!node)return;
      const loaded=()=>node.tagName==='IMG'?node.complete&&node.naturalWidth>0:node.readyState>=2;
      setReady(loaded());
      if(!loaded())timer=setTimeout(()=>{
        if(!loaded()&&root.contains(node)&&!node.controls)mediaFailed({target:node});
      },12000);
    }
    const observer=new MutationObserver(observeSlide);
    observer.observe(root,{childList:true,subtree:true});
    observeSlide();
    return ()=>{
      clearTimeout(timer);
      observer.disconnect();
      root.removeEventListener('load',settled,true);
      root.removeEventListener('loadeddata',settled,true);
    };
  },[]);
  function mediaFailed({target}){
    const url=target.getAttribute('src');
    setReady(false);
    setBroken(previous=>previous.includes(url)?previous:[...previous,url]);
  }
  const amount=n=>(Number(n)/100).toFixed(2)+' '+p.currency;
  return <article className="home-feature" data-media-state={ready?'ready':!media.length?'fallback':'loading'}>
    <div className="feature-visual"><div ref={art} className="home-feature-art">
    <span className="cutout ticket paper-placeholder" aria-hidden="true"/>
    {media.length===1&&media[0].media_type.startsWith('image/')?
      <div className="pruvs-campaign-media-carousel"><img decoding="async" className="pruvs-campaign-creative-media" src={media[0].media_url} alt={media[0].media_alt||p.headline} onLoad={()=>setReady(true)} onError={mediaFailed}/></div>:
      media.length>0?<CampaignGallery key={broken.length} assets={media} alt={p.headline} translate={t} onMediaReady={()=>setReady(true)}
      onMediaError={mediaFailed} mediaControls parentSwipe photoMs={HOME_PHOTO_MS}/>:broken.length>0?
      <button type="button" className="media-retry" onClick={()=>setBroken([])}>{t('Retry')}</button>:null}
    </div>
      <div className="feature-image-heading"><div className="feature-merchant merchant-brand">{!logoBroken&&/^https:\/\//i.test(p.merchant_logo_url||'')?<img className="merchant-widget-logo" src={p.merchant_logo_url} alt="" decoding="async" onError={()=>setLogoBroken(true)}/>:<span className="merchant-widget-initial" aria-hidden="true">{String(p.store_name||p.merchant_name||'?').trim().slice(0,1).toUpperCase()}</span>}<span><strong>{p.store_name||p.merchant_name}</strong>{p.store_name&&p.merchant_name&&normalize(p.store_name)!==normalize(p.merchant_name)&&<> · <span>{p.merchant_name}</span></>}</span></div>
      <h3>{p.headline}</h3></div>
      <p className="feature-terms">
        <span>{p.stamps_required} {t(p.stamps_required===1?'receipt':'receipts')}</span>
        {Number(p.min_purchase_minor)>0&&<span>{t('Minimum')} {amount(p.min_purchase_minor)}</span>}
        {p.reward_minor!=null&&<strong className="poster-reward"><b>{amount(p.reward_minor)}</b><span>{t('reward')}</span></strong>}
      </p>
    </div>
    <div className="feature-copy">
      <div className="feature-actions">
        {p.is_live===false||p.receipt_activation_ready===false?
          <span className="muted" role="status">{t('This campaign is not currently accepting purchase verification.')}</span>:
          <Link className="program-link" aria-label={t('See loyalty program')} to={'/rewards?program='+encodeURIComponent(p.program_id)}><span>{t('View offer')}</span><ArrowUpRight size={17}/></Link>}
        <details onToggle={e=>onRead(e.currentTarget.open,p.id)}>
          <summary aria-label={t('Details & directions')}><span>{t('Details')}</span><ChevronDown size={16}/></summary>
          <div className="feature-details">
            {p.message&&<p>{p.message}</p>}
            {p.store_address&&<p>{p.store_address}</p>}
            <OfferLocation promotion={p} compact/>
          </div>
        </details>
      </div>
    </div>
  </article>;
}
