import React,{useId} from 'react';

// Two cubic edges with interpolated glass ribs, sized by the surrounding heading.
const ribbon=Array.from({length:42},(_,i)=>{
 const f=i/41;
 return {d:'M '+(7+21*f)+' '+(65+24*f)+' C '+(28+10*f)+' '+(-30+57*f)+' '+(65+10*f)+' '+(130-14*f)+' '+(109+22*f)+' '+(46+22*f)+' S '+(171+9*f)+' '+(2+29*f)+' '+(194-6*f)+' '+(25+24*f),edge:i===0||i===41};
});
export default function GlassRibbon(){
 const id=useId();
 return <svg viewBox="0 -6 204 112" className="glass-ribbon" fill="none" aria-hidden="true">
   <defs>
    <linearGradient id={id} x1="0%" y1="50%" x2="100%" y2="35%">
     {['#1253e8','#89d1ff','#2262ff','#092c9b','#7ecaff','#346eff','#0945d2','#81bfff'].map((color,i)=><stop key={i} offset={i/7} stopColor={color}/>)}
    </linearGradient>
   </defs>
   <g stroke={'url(#'+id+')'}>{ribbon.map(({d,edge},i)=><path key={i} pathLength="1" d={d} strokeWidth={edge?1.35:.65} opacity={edge?1:.85}/>)}</g>
 </svg>
}
