import React, {useEffect, useRef, useState} from 'react';
import {ChevronLeft, ChevronRight} from 'lucide-react';
import {t} from './i18n';
import './campaign-carousel.css';
import {campaignMediaAssets} from './CampaignGallery.jsx';

const MOTION_QUERY = '(prefers-reduced-motion: reduce)';
const ROTATION_DELAY = 8000;
export const HOME_PHOTO_MS=2500;

export function homeGesture(start,end,previous){
  if(!start||start.id!==end.id||start.widget!==end.widget)return 'cancel';
  const dx=end.x-start.x,dy=end.y-start.y;
  if(Math.abs(dx)>=40&&Math.abs(dx)>Math.abs(dy)*1.25)return dx<0?'next':'previous';
  if(Math.hypot(dx,dy)>10||end.time-start.time>450)return 'cancel';
  if(previous&&previous.widget===end.widget&&end.time-previous.time<=340&&
    Math.hypot(end.x-previous.x,end.y-previous.y)<=30)return 'open';
  return 'tap';
}

// Allow each photo and the generated movie time to play before rotating.
export function homeDwell(assets){
  return Math.max(6000,assets.reduce((ms,a)=>ms+(a.media_type.startsWith('video/')?15000:HOME_PHOTO_MS),0)+1200);
}

export function campaignDwell(campaign){
  const assets=campaignMediaAssets(campaign,campaign?.gallery||[]);
  return Math.max(ROTATION_DELAY, assets.reduce((ms,a)=>ms+(a.media_type.startsWith('video/')?15000:5000),0)+3000);
}

export function livePromotions(promotions, {homeWidgets=false}={}) {
  const byId = new Map();
  const now = Date.now();
  for (const promotion of promotions) {
    if (!promotion || typeof promotion!=='object' || !promotion.id || !promotion.program_id || byId.has(promotion.id)) continue;
    if (promotion.status && promotion.status !== 'published') continue;
    const displayOnly = homeWidgets && promotion.widget_visible === true;
    if (!displayOnly && (promotion.is_live === false || promotion.receipt_activation_ready === false)) continue;
    if (promotion.expires_at && !(Date.parse(promotion.expires_at) > now)) continue;
    byId.set(promotion.id, promotion);
  }
  return [...byId.values()];
}

export default function CampaignCarousel({campaigns, label, initialCampaignId, renderCampaign, spotlight=false, freeze=false, home}) {
  const region = useRef(null);
  const remainingDelay = useRef(null);
  const pointerStartX = useRef(null);
  const [selectedId, setSelectedId] = useState(initialCampaignId);
  const [direction, setDirection] = useState('next');
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [touching, setTouching] = useState(false);
  const [visible, setVisible] = useState(() => !document.hidden);
  const [inView, setInView] = useState(() => typeof IntersectionObserver === 'undefined');
  const [visibleCount, setVisibleCount] = useState(1);
  const [reduceMotion, setReduceMotion] = useState(() => Boolean(window.matchMedia?.(MOTION_QUERY).matches));

  const count = campaigns.length;
  const index = Math.max(0, campaigns.findIndex(campaign => campaign.id === selectedId));
  const current = campaigns[index];
  const dwell=home?homeDwell(home.assets(current)):spotlight?campaignDwell(current):ROTATION_DELAY;
  useEffect(()=>{remainingDelay.current=null},[current?.id,dwell]);
  const nextId = campaigns[(index + 1) % count]?.id;
  const shownCount = Math.min(spotlight?1:visibleCount, count);
  const visibleCampaigns = Array.from({length: shownCount}, (_, offset) => campaigns[(index + offset) % count]);
  const lastTap=useRef(null);
  const tapTimer=useRef(null);
  const [pending,setPending]=useState(false);
  function cancelTap(){
    clearTimeout(tapTimer.current);
    lastTap.current=null;
    setPending(false);
  }
  useEffect(()=>{
    cancelTap();
    pointerStartX.current=null;
    setTouching(false);
    return ()=>clearTimeout(tapTimer.current);
  },[current?.id]);
  const pausedByInteraction = (!home&&hovered) || focused || touching || pending || freeze;
  const rotationAvailable = count > shownCount && !reduceMotion && visible && inView;
  const rotating = rotationAvailable && !pausedByInteraction;

  const move = offset => {
    if (count <= shownCount) return;
    cancelTap();
    home?.close();
    remainingDelay.current = null;
    setDirection(offset > 0 ? 'next' : 'previous');
    setSelectedId(campaigns[(index + offset + count) % count].id);
  };

  useEffect(() => {
    const update = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', update);
    return () => document.removeEventListener('visibilitychange', update);
  }, []);

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting));
    observer.observe(region.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if(spotlight)return;
    const update = width => setVisibleCount(width >= 980 ? 3 : width >= 560 ? 2 : 1);
    const measure = () => update(region.current?.getBoundingClientRect().width || window.innerWidth);
    measure();
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', measure);
      return () => window.removeEventListener('resize', measure);
    }
    const observer = new ResizeObserver(([entry]) => update(entry.contentRect.width));
    observer.observe(region.current);
    return () => observer.disconnect();
  }, [spotlight]);

  useEffect(() => {
    const preference = window.matchMedia?.(MOTION_QUERY);
    if (!preference) return;
    const update = () => setReduceMotion(preference.matches);
    if (preference.addEventListener) preference.addEventListener('change', update);
    else preference.addListener?.(update);
    return () => {
      if (preference.removeEventListener) preference.removeEventListener('change', update);
      else preference.removeListener?.(update);
    };
  }, []);

  useEffect(() => {
    if (!rotating) return;
    if(remainingDelay.current===null)remainingDelay.current=dwell;
    const startedAt = Date.now();
    let completed = false;
    const timer = window.setTimeout(() => {
      completed = true;
      remainingDelay.current = null;
      setDirection('next');
      setSelectedId(nextId);
    }, remainingDelay.current);
    return () => {
      window.clearTimeout(timer);
      if (!completed) remainingDelay.current = Math.max(0, remainingDelay.current - (Date.now() - startedAt));
    };
  }, [rotating, current?.id, nextId,dwell]);

  return <div ref={region} className="campaign-carousel" role="region" aria-label={label}
    aria-roledescription={count > 1 ? t('carousel') : undefined}
    tabIndex={(home||(spotlight&&count>1))?0:undefined}
    onKeyDown={event=>{
      if(!spotlight||event.target!==event.currentTarget)return;
      if(home&&event.key==='Enter'){event.preventDefault();home.open(current);return}
      if(home&&event.key===' '){event.preventDefault();home.toggle();return}
      if(event.key==='ArrowRight'||event.key==='ArrowLeft'){
        event.preventDefault();move(event.key==='ArrowRight'?1:-1);
      }
    }}
    onFocusCapture={event => {
      if(home)setFocused(event.target.matches(':focus-visible'));
      else if (!event.currentTarget.contains(event.relatedTarget)) setFocused(true);
    }}
    onBlurCapture={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
    }}
    onMouseEnter={() => {if(!home)setHovered(true)}} onMouseLeave={() => {if(!home)setHovered(false)}}>
    <div className="campaign-carousel-touch-area"
      onPointerDown={event => {
        if(home){
          if(!event.isPrimary||event.button!==0||event.target.closest('button,a,summary,details,input,video[controls]')){
            cancelTap();
            pointerStartX.current=null;
            setTouching(false);
            return;
          }
          event.currentTarget.setPointerCapture?.(event.pointerId);
          pointerStartX.current={x:event.clientX,y:event.clientY,id:event.pointerId,time:event.timeStamp,widget:current.id};
          setFocused(false);
          setTouching(true);
          return;
        }
        if (event.pointerType !== 'touch') return;
        pointerStartX.current = {x:event.clientX,y:event.clientY};
        setTouching(true);
      }}
      onPointerUp={event => {
        if(home){
          const start=pointerStartX.current;
          if(!start||start.id!==event.pointerId)return;
          pointerStartX.current=null;
          setTouching(false);
          const end={x:event.clientX,y:event.clientY,id:event.pointerId,time:event.timeStamp,widget:current.id};
          const gesture=homeGesture(start,end,lastTap.current);
          cancelTap();
          if(gesture==='open')home.open(current);
          if(gesture==='next'||gesture==='previous')move(gesture==='next'?1:-1);
          if(gesture==='tap'){
            lastTap.current=end;
            setPending(true);
            tapTimer.current=setTimeout(()=>{cancelTap();home.toggle()},350);
          }
          return;
        }
        if (event.pointerType !== 'touch') return;
        const startX = pointerStartX.current;
        pointerStartX.current = null;
        setTouching(false);
        if (startX === null) return;
        const distance = event.clientX - startX.x;
        if(Math.abs(event.clientY-startX.y)>Math.abs(distance))return;
        if (Math.abs(distance) >= 40) move(distance < 0 ? 1 : -1);
      }}
      onLostPointerCapture={event=>{
        if(home&&pointerStartX.current?.id===event.pointerId){
          pointerStartX.current=null;
          setTouching(false);
          cancelTap();
        }
      }}
      onPointerCancel={() => {
        cancelTap();
        pointerStartX.current = null;
        setTouching(false);
      }}>
    <div className="campaign-carousel-viewport" aria-live={spotlight&&!rotating?"polite":"off"}
      style={{'--campaigns-visible': shownCount}}>
      {visibleCampaigns.map((campaign, offset) => <div className="campaign-carousel-slide" key={campaign.id} data-direction={direction}
        role={count > 1 ? 'group' : undefined} aria-roledescription={count > 1 ? t('slide') : undefined}
        aria-label={count > 1 ? t('{current} of {total}').replace('{current}', ((index + offset) % count) + 1).replace('{total}', count) : undefined}>
        {renderCampaign(campaign)}
      </div>)}
    </div>
    </div>
    {(count > 1 || home) && <div className="campaign-carousel-status">
      <div className="campaign-carousel-position" aria-hidden="true">
        <span>{index + 1}/{count}</span>
        <div className="campaign-carousel-progress"><i key={current?.id} style={{animationDuration:dwell+'ms'}} data-active={rotationAvailable}
          data-paused={pausedByInteraction}/></div>
      </div>
      {count > shownCount && <div className="campaign-carousel-navigation">
        <button type="button" aria-label={t('Previous campaign')} onClick={event => {
          move(-1);
          if (event.detail) event.currentTarget.blur();
        }}><ChevronLeft size={18} aria-hidden="true"/></button>
        <button type="button" aria-label={t('Next campaign')} onClick={event => {
          move(1);
          if (event.detail) event.currentTarget.blur();
        }}><ChevronRight size={18} aria-hidden="true"/></button>
      </div>}
    </div>}
  </div>;
}
