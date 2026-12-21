import React,{useEffect,useRef,useState} from 'react';

const MEDIA_TYPES=new Set(['image/jpeg','image/png','image/webp','image/gif','video/mp4','video/webm']);
const usable=asset=>MEDIA_TYPES.has(asset?.media_type)&&/^(https:\/\/|blob:)/i.test(asset?.media_url||'');

// Source photos and the finished movie are separate assets in one playback list.
export function campaignMediaAssets(primary,gallery=[]){
  const photos=(Array.isArray(gallery)?gallery:[]).filter(usable).slice(0,5);
  const motion=primary?.media_type==='image/gif'||primary?.media_type?.startsWith('video/');
  const candidates=photos.length?[...photos,...(motion&&usable(primary)?[primary]:[])]:[primary];
  return uniqueMedia(candidates);
}

function uniqueMedia(assets){
  const seen=new Set();
  return assets.filter(asset=>{
    if(!usable(asset)||seen.has(asset.media_url))return false;
    seen.add(asset.media_url);return true;
  });
}

export default function CampaignMediaCarousel({assets=[],alt='',onMediaError,onMediaReady,translate=t=>t,initialMediaUrl,mediaControls=false,photoMs=5000,parentSwipe=false}){
  const items=uniqueMedia(Array.isArray(assets)?assets:[]).slice(0,6);
  const signature=items.map(a=>a.media_url+'|'+a.media_type).join('\n');
  const [index,setIndex]=useState(0),[readyUrl,setReadyUrl]=useState('');
  const [intent,setIntent]=useState(null),[blocked,setBlocked]=useState(false);
  const [touching,setTouching]=useState(false);
  const [reduceMotion,setReduceMotion]=useState(()=>Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches));
  const [visible,setVisible]=useState(()=>!document.hidden);
  const [inView,setInView]=useState(()=>typeof IntersectionObserver==='undefined');
  const region=useRef(null),videoRef=useRef(null),pointerStart=useRef(null);
  const current=items[Math.min(index,items.length-1)];
  const playing=intent??!reduceMotion;
  const paused=!playing||!visible||!inView||touching;
  const isVideo=current?.media_type?.startsWith('video/');
  const advance=()=>setIndex(i=>(i+1)%Math.max(1,items.length));

  useEffect(()=>{setIndex(Math.max(0,items.findIndex(a=>a.media_url===initialMediaUrl)));setReadyUrl('');setBlocked(false)},[signature,initialMediaUrl]);
  useEffect(()=>setBlocked(false),[current?.media_url]);
  useEffect(()=>{
    const preference=window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if(!preference)return;
    const update=()=>setReduceMotion(preference.matches);
    preference.addEventListener?.('change',update);
    return()=>preference.removeEventListener?.('change',update);
  },[]);
  useEffect(()=>{
    const update=()=>setVisible(!document.hidden);
    document.addEventListener('visibilitychange',update);
    return()=>document.removeEventListener('visibilitychange',update);
  },[]);
  useEffect(()=>{
    if(typeof IntersectionObserver==='undefined'||!region.current)return;
    const observer=new IntersectionObserver(([entry])=>setInView(entry.isIntersecting));
    observer.observe(region.current);
    return()=>observer.disconnect();
  },[signature]);
  useEffect(()=>{
    if(!isVideo||!videoRef.current)return;
    const video=videoRef.current;
    if(paused){video.pause();return;}
    let active=true;
    const started=video.play();
    started?.catch(()=>{if(active)setBlocked(true)});
    return()=>{active=false;video.pause()};
  },[paused,isVideo,current?.media_url]);
  useEffect(()=>{
    if(paused||isVideo||items.length<2||readyUrl!==current?.media_url)return;
    const timer=window.setTimeout(advance,photoMs);
    return()=>window.clearTimeout(timer);
  },[paused,isVideo,items.length,index,readyUrl,current?.media_url,photoMs]);
  if(!current)return null;
  const loaded=event=>{setReadyUrl(current.media_url);onMediaReady?.(event)};
  const failed=event=>{onMediaError?.(event);if(items.length>1)advance()};
  return <div ref={region} className="pruvs-campaign-media-carousel" role="group"
    aria-label={translate('Campaign media')} aria-roledescription={items.length>1?'carousel':undefined}
    onPointerDown={event=>{
      if(parentSwipe||(event.pointerType!=='touch'&&event.pointerType!=='pen'))return;
      // Media swipes must not also move the surrounding campaign carousel.
      event.stopPropagation();
      if(event.target.closest('button,video[controls]'))return;
      pointerStart.current={id:event.pointerId,x:event.clientX,y:event.clientY};
      setTouching(true);
    }}
    onPointerUp={event=>{
      if(parentSwipe||(event.pointerType!=='touch'&&event.pointerType!=='pen'))return;
      event.stopPropagation();
      const start=pointerStart.current;pointerStart.current=null;setTouching(false);
      if(!start||start.id!==event.pointerId||items.length<2)return;
      const dx=event.clientX-start.x,dy=event.clientY-start.y;
      if(Math.abs(dx)>=40&&Math.abs(dx)>Math.abs(dy))
        setIndex(i=>(i+(dx<0?1:items.length-1))%items.length);
    }}
    onPointerCancel={event=>{if(parentSwipe)return;event.stopPropagation();pointerStart.current=null;setTouching(false)}}>
    {isVideo?<video ref={videoRef} key={current.media_url} className="pruvs-campaign-creative-media"
      src={current.media_url} aria-label={current.media_alt||alt} muted playsInline
      autoPlay={!paused} controls={blocked||(reduceMotion&&!playing)} loop={items.length===1}
      preload="auto" onLoadedData={loaded} onError={failed}
      onEnded={()=>{if(!paused&&items.length>1)advance()}}/>:
      <img key={current.media_url} className="pruvs-campaign-creative-media" src={current.media_url}
        alt={current.media_alt||alt} onLoad={loaded} onError={failed}/>}
    {mediaControls&&items.length>1&&<div className="pruvs-media-stepper" role="group" aria-label={translate('Story slides')}>
      <button type="button" aria-label={translate('Previous media')} onClick={()=>setIndex(i=>(i+items.length-1)%items.length)}>‹</button>
      <span>{index+1}/{items.length}</span>
      <button type="button" aria-label={translate('Next media')} onClick={advance}>›</button>
      {items.some(a=>a.media_type.startsWith('video/'))&&<button type="button" aria-label={translate('Play story')} onClick={()=>{setIndex(items.findIndex(a=>a.media_type.startsWith('video/')));setIntent(true)}}>▷</button>}
    </div>}
    {(items.length>1||isVideo)&&<button type="button" className="pruvs-campaign-playback"
      aria-label={translate(playing?'Pause carousel':'Play carousel')}
      onClick={()=>setIntent(!playing)}>
      <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true">
        {playing?<path d="M6 4h4v16H6zm8 0h4v16h-4z"/>:<path d="m7 4 14 8-14 8z"/>}
      </svg>
    </button>}
  </div>;
}
