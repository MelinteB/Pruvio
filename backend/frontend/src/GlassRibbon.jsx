import React,{useEffect,useId,useRef,useState} from 'react';

// Continuous curved optical surface, with shaded faces and fine glass ribs.
// No WebGL, video, network assets or running animation loop.
const rib=(f)=>'M '+(7+21*f)+' '+(65+24*f)+' C '+(28+10*f)+' '+(-30+57*f)+' '+(65+10*f)+' '+(130-14*f)+' '+(109+22*f)+' '+(46+22*f)+' S '+(171+9*f)+' '+(2+29*f)+' '+(194-6*f)+' '+(25+24*f);
// The closed face follows both original cubic edges in opposite directions.
const face='M7 65 C28 -30 65 130 109 46 S171 2 194 25 L188 49 C180 31 187 20 131 68 C75 116 38 27 28 89 Z';
const ribs=Array.from({length:44},(_,i)=>rib(i/43));
export default function GlassRibbon(){
 const id=useId();
 const ref=useRef(null);
 const [visible,setVisible]=useState(()=>!document.hidden);
 const [inView,setInView]=useState(true);
 useEffect(()=>{
  const update=()=>setVisible(!document.hidden);
  document.addEventListener('visibilitychange',update);
  const observer=typeof IntersectionObserver!=='undefined'?new IntersectionObserver(([entry])=>setInView(entry.isIntersecting)):null;
  if(ref.current)observer?.observe(ref.current);
  return()=>{document.removeEventListener('visibilitychange',update);observer?.disconnect()};
 },[]);
 const key=s=>id+'-'+s;
 return <svg ref={ref} data-motion-paused={!visible||!inView} viewBox="-12 -18 232 144" className="glass-ribbon" fill="none" aria-hidden="true" focusable="false">
  <defs>
   <linearGradient id={key('glass')} x1="0%" y1="15%" x2="100%" y2="65%">
    {['#bde7ff','#549cff','#1344d1','#8ed8ff','#0528a4','#1458f4','#bcecff'].map((c,i)=><stop key={i} offset={i/6} stopColor={c}/>)}
   </linearGradient>
   <linearGradient id={key('light')} x1="0%" y1="0%" x2="20%" y2="100%"><stop stopColor="#fff" stopOpacity=".95"/><stop offset=".44" stopColor="#98d9ff" stopOpacity=".12"/><stop offset=".8" stopColor="#041b94" stopOpacity=".56"/><stop offset="1" stopColor="#b8eeff" stopOpacity=".72"/></linearGradient>
   <linearGradient id={key('ribs')} x1="0%" y1="0%" x2="100%" y2="60%"><stop stopColor="#e4f6ff"/><stop offset=".35" stopColor="#9cd8ff"/><stop offset=".58" stopColor="#2050cb"/><stop offset=".82" stopColor="#d1f3ff"/><stop offset="1" stopColor="#65aaff"/></linearGradient>
   <radialGradient id={key('shadow')}><stop stopColor="#3674e5" stopOpacity=".3"/><stop offset="1" stopColor="#3674e5" stopOpacity="0"/></radialGradient>
   <clipPath id={key('clip')}><path d={face}/></clipPath>
  </defs>
  <ellipse cx="104" cy="99" rx="91" ry="12" fill={'url(#'+key('shadow')+')'}/>
  <g className="glass-object"><g className="glass-flex">
   <path d={face} fill={'url(#'+key('glass')+')'} stroke="#76adff" strokeWidth=".55"/>
   <path d={face} fill={'url(#'+key('light')+')'}/>
   <g clipPath={'url(#'+key('clip')+')'} stroke={'url(#'+key('ribs')+')'}>{ribs.map((d,i)=><path key={i} d={d} strokeWidth=".48" opacity={i%4===0?.85:.58}/>)}</g>
   <path d={rib(0)} stroke="#e2f5ff" strokeWidth="1.15"/>
   <path d={rib(1)} stroke="#1857dc" strokeWidth="1.05" opacity=".8"/>
  </g></g>
 </svg>
}
