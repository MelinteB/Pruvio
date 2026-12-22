import React,{useEffect,useRef,useState} from 'react';
import CampaignGallery from './CampaignMediaCarousel.jsx';

function normalize(text){
  return String(text??'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
}
export default function CampaignWidget({campaign:p,onReady,assets,cover,translate:t,children,initialMediaUrl,onFailure,photoMs=2500}){
  const [broken,setBroken]=useState([]);
  const [ready,setReady]=useState(false);
  const [logoBroken,setLogoBroken]=useState(false);
  useEffect(()=>setLogoBroken(false),[p.merchant_logo_url]);
  const media=assets.filter(a=>!broken.includes(a.media_url));
  if(!media.length&&cover&&!broken.includes(cover.media_url))media.push(cover);
  const notify=useRef(onReady);notify.current=onReady;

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
    onFailure?.(url);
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
      onMediaError={mediaFailed} mediaControls parentSwipe photoMs={photoMs} initialMediaUrl={initialMediaUrl}/>:broken.length>0?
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
        {children}
      </div>
    </div>
  </article>;
}
