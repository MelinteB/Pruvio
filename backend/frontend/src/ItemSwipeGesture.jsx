import { t, getLanguage } from './i18n';
import React, {useRef, useState, useLayoutEffect} from 'react';
import {itemSharePreviewGradient} from './participant-colors';

export default function ItemSwipeGesture({
  item, own, max, step, disabled, onSelect, participantId, colors, className, style, children
}){
  const active=useRef(null);
  const tap=useRef(null);
  const [preview,setPreview]=useState(null);
  const ro=getLanguage()==='ro';
  const limit=Number(max.toFixed(3));
  const clamp=v=>Math.min(limit,Math.max(0,Number(v.toFixed(3))));
  const latest=useRef(onSelect);
  useLayoutEffect(()=>{latest.current=onSelect});
  function stop(){
    clearTimeout(active.current?.timer);
    clearTimeout(tap.current?.timer);
    active.current=tap.current=null;
  }
  function cancel(){
    stop();
    setPreview(null);
  }
  // Release cannot overwrite a live change to this item's availability.
  useLayoutEffect(()=>{
    cancel();
    window.addEventListener('blur',cancel);
    document.addEventListener('visibilitychange',cancel);
    return ()=>{
      stop();
      window.removeEventListener('blur',cancel);
      document.removeEventListener('visibilitychange',cancel);
    };
  },[own,limit,disabled,item.item_id,participantId]);
  function commit(value){
    cancel();
    const next=clamp(value);
    if(!disabled&&Math.abs(next-own)>.0001)latest.current(next);
  }
  function pointerDown(e){
    if(disabled||limit<=0||e.button>0||(e.pointerType==='touch'&&e.isPrimary===false)||e.target.closest('button,input,select,a,textarea,[role="button"],[contenteditable]'))return;
    const second=tap.current&&Math.hypot(e.clientX-tap.current.x,e.clientY-tap.current.y)<28;
    cancel();
    const entry={id:e.pointerId,x:e.clientX,y:e.clientY,width:e.currentTarget.getBoundingClientRect().width||300,
      second,swipe:false,held:false,target:own};
    active.current=entry;
    function repeat(){
      if(active.current!==entry||entry.swipe)return;
      entry.held=true;
      entry.target=clamp(Math.floor(entry.target)+1);
      setPreview(entry.target);
      if(entry.target<limit)entry.timer=setTimeout(repeat,220);
    }
    entry.timer=setTimeout(repeat,440);
    try{e.currentTarget.setPointerCapture?.(e.pointerId)}catch{}
  }
  function pointerMove(e){
    const entry=active.current;
    if(!entry||entry.id!==e.pointerId||entry.held)return;
    const dx=e.clientX-entry.x,dy=e.clientY-entry.y;
    if(!entry.swipe){
      if(Math.abs(dy)>10&&Math.abs(dy)>=Math.abs(dx))return cancel();
      if(Math.abs(dx)<16||Math.abs(dx)<Math.abs(dy)*1.25)return;
      entry.swipe=true;
      clearTimeout(entry.timer);
    }
    // Distance relative to the starting quantity, independent of where the finger landed.
    const units=Math.max(1,Math.ceil(limit));
    const stride=Math.max(28,Math.min(100,entry.width/units));
    const delta=Math.abs(dx)<12?0:Math.sign(dx)*Math.max(1,Math.round(Math.abs(dx)/stride));
    entry.target=clamp(own+delta);
    setPreview(entry.target);
  }
  function pointerUp(e){
    const entry=active.current;
    if(!entry||entry.id!==e.pointerId)return;
    clearTimeout(entry.timer);
    active.current=null;
    if(entry.swipe||entry.held)return commit(entry.target);
    if(entry.second)return commit(Math.abs(own-.5)<.0001?1:.5);
    // Wait out the double tap before sending a single selection request.
    setPreview(clamp(1));
    tap.current={x:e.clientX,y:e.clientY,timer:setTimeout(()=>commit(1),310)};
  }
  // Apply the same participant shares and colors as the saved item.
  // Swiping never covers other participants' allocations with an unrelated overlay.
  const shareStyle={...style};
  if(preview!==null){
    const gradient=itemSharePreviewGradient(item,colors,participantId,preview);
    if(gradient)shareStyle['--item-share-background']=gradient;
    else delete shareStyle['--item-share-background'];
  }
  return <div className={className+' pruvs-v7151-swipe-card'+(disabled?' gesture-disabled':'')} style={shareStyle}
    onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerUp}
    onPointerCancel={cancel} onLostPointerCapture={e=>{if(active.current?.id===e.pointerId)cancel()}}
    onContextMenu={e=>{if(active.current)e.preventDefault()}}
    aria-label={item.name+' · '+(ro?'Atinge pentru o unitate. Atinge de două ori pentru jumătate sau o unitate. Glisează dreapta pentru a adăuga, stânga pentru a scădea. Ține apăsat pentru mai multe.':'Tap for one. Double tap for half or one. Swipe right to add, left to remove. Hold to add more.')}>
      {children}
      {preview!==null&&<span className="pruvs-v7151-gesture-hint" role="status">{ro?'Tu':'You'} · {preview===.5?'½':preview} {t("of")} {limit}</span>}
    </div>;
}
