import React, {useEffect, useRef, useState} from 'react';

export default function ReceiptPhoto({preview,label}) {
  const box=useRef(null), image=useRef(null), scale=useRef(1);
  const [percent,setPercent]=useState(100);
  const [guide,setGuide]=useState(true);
  function zoom(value,x,y,anchor) {
    const view=box.current;
    if(!view||!image.current)return;
    const next=Math.max(1,Math.min(5,value));
    x=x??view.clientWidth/2;
    y=y??view.clientHeight/2;
    const left=anchor?.left??(view.scrollLeft+x)/scale.current;
    const top=anchor?.top??(view.scrollTop+y-view.clientHeight/2)/scale.current;
    image.current.style.width=(next*100)+'%';
    view.scrollLeft=left*next-x;
    view.scrollTop=top*next-y+view.clientHeight/2;
    scale.current=next;
    setPercent(Math.round(next*100));
  }
  useEffect(()=>{
    const view=box.current;
    let pinch,drag;
    function gesture(e){
      const [a,b]=e.touches;
      if(!a){pinch=drag=null;return;}
      if(e.cancelable)e.preventDefault();
      if(!b){
        pinch=null;
        if(!drag||e.type!=='touchmove'){
          drag={x:a.clientX+view.scrollLeft,y:a.clientY+view.scrollTop};
        }else{
          view.scrollLeft=drag.x-a.clientX;
          view.scrollTop=drag.y-a.clientY;
        }
        return;
      }
      drag=null;
      const rect=view.getBoundingClientRect();
      const x=(a.clientX+b.clientX)/2-rect.left,y=(a.clientY+b.clientY)/2-rect.top;
      const distance=Math.max(1,Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY));
      if(!pinch)pinch={left:(view.scrollLeft+x)/scale.current,top:(view.scrollTop+y-view.clientHeight/2)/scale.current,ratio:scale.current/distance};
      zoom(distance*pinch.ratio,x,y,pinch);
    }
    const events=['touchstart','touchmove','touchend','touchcancel'];
    events.forEach(type=>view.addEventListener(type,gesture,{passive:false}));
    return ()=>events.forEach(type=>view.removeEventListener(type,gesture));
  },[]);
  const control={minWidth:40,minHeight:40,padding:'4px 8px'};
  return <div>
    <div style={{display:'flex',gap:4,alignItems:'center',flexWrap:'wrap',marginBottom:6}}>
      <button style={control} type="button" aria-label={label('Zoom out','Micșorează')} disabled={percent<=100} onClick={()=>zoom(scale.current-.5)}>−</button>
      <button style={control} type="button" aria-label={label('Reset zoom','Resetează zoomul')} onClick={()=>zoom(1)}>{percent}%</button>
      <button style={control} type="button" aria-label={label('Zoom in','Mărește')} disabled={percent>=500} onClick={()=>zoom(scale.current+.5)}>+</button>
      <button style={control} type="button" aria-pressed={guide} onClick={()=>setGuide(!guide)}>{label('Line guide','Ghid rând')}</button>
    </div>
    <div style={{position:'relative',overflow:'hidden',borderRadius:10,background:'#eee'}}>
      <div ref={box} tabIndex={0} role="region" aria-label={label('Receipt photo','Fotografia bonului')}
        style={{height:'30dvh',overflow:'auto',touchAction:'none',overscrollBehavior:'contain',overflowAnchor:'none'}}>
        <img ref={image} alt={label('Receipt photo','Fotografia bonului')} src={preview} draggable={false}
          style={{display:'block',width:'100%',maxWidth:'none',maxHeight:'none',height:'auto',marginBlock:'15dvh',userSelect:'none'}}/>
      </div>
      {guide&&<div aria-hidden="true" style={{position:'absolute',inset:'calc(50% - 17px) 0 auto',height:34,borderBlock:'2px solid #087ab9',pointerEvents:'none',boxShadow:'0 0 0 100vh rgba(0,0,0,.18)'}}/>}
    </div>
  </div>;
}
