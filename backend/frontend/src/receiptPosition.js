import {useEffect,useRef,useState} from 'react';
import {getLocalReceipt} from './localReceipts';

function decimal(value,max){
  const text=String(value).trim().replace(',','.');
  if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(text)||Math.abs(Number(text))>max)return null;
  return Number(text);
}
export function point(fields){
  const latitude=decimal(fields?.latitude,90),longitude=decimal(fields?.longitude,180);
  return latitude===null||longitude===null?null:{latitude,longitude};
}
export function savedPosition(state){
  const coords=point(state);
  return coords&&point(state.gps)?{...coords,gps:point(state.gps),source:state.source}:null;
}
export function outside(a,b,radius){
  if(!a||!b||!radius)return false;
  const rad=Math.PI/180;
  const h=Math.sin((a.latitude-b.latitude)*rad/2)**2+
    Math.cos(a.latitude*rad)*Math.cos(b.latitude*rad)*Math.sin((a.longitude-b.longitude)*rad/2)**2;
  return 12742017.6*Math.asin(Math.sqrt(Math.min(1,h)))>radius;
}
function locate(){
  return new Promise((resolve,reject)=>{
    navigator.geolocation.getCurrentPosition(({coords})=>{
      const pair=point(coords);
      if(!pair)return reject(Error('Invalid location'));
      resolve({latitude:+pair.latitude.toFixed(6),longitude:+pair.longitude.toFixed(6),accuracy:coords.accuracy});
    },reject,{enableHighAccuracy:true,maximumAge:0,timeout:12000});
  });
}
const empty={latitude:'',longitude:'',source:'empty'};
export function useReceiptPosition(active=false,uid,id,strict=false){
  const [state,set]=useState(empty);
  const revision=useRef(0);
  function reset(){revision.current++;set(empty)}
  function edit(name,value){
    revision.current++;
    set(old=>({...old,[name]:value,source:'manual',loading:false,failed:false}));
  }
  async function refresh(saved=false){
    const token=++revision.current;
    set(old=>({...old,loading:true,failed:false}));
    try{
      const cached=saved&&uid&&id?(await Promise.resolve(getLocalReceipt(uid,id)).catch(()=>null))?.position:null;
      if(token!==revision.current)return;
      const scan=strict?(point(cached?.gps)||(cached?.source==='manual'?null:point(cached))):point(cached);
      const fix=scan||await locate();
      const original=scan&&point(cached.gps);
      if(token===revision.current)set({...fix,gps:original||point(fix),
        source:scan?(!strict&&original&&cached.source==='manual'?'manual':'scan'):'current'});
    }catch{
      if(token===revision.current)set(old=>({...old,loading:false,failed:true}));
    }
  }
  useEffect(()=>{
    reset();
    if(active)void refresh(true);
    return ()=>{revision.current++};
  },[active,uid,id,strict]);
  return {state,refresh,reset,edit};
}
