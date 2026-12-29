import React,{useEffect,useRef,useState} from 'react'
import maplibre from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

const style=()=> 'https://tiles.openfreemap.org/styles/'+(document.documentElement.dataset.appearance==='dark'?'dark':
  (['positron','bright','liberty'].includes(import.meta.env.VITE_LIVE_STYLE)?import.meta.env.VITE_LIVE_STYLE:'liberty'))

export default function PlaceMap({venues,select,move,initial,focus}){
 const el=useRef(),map=useRef(),pins=useRef([]),[tick,redraw]=useState(0),[error,fail]=useState(false)
 useEffect(()=>{
   let m
   try{
     m=map.current=new maplibre.Map({container:el.current,style:style(),center:[initial.lon,initial.lat],zoom:15,maxZoom:19,renderWorldCopies:false})
   }catch{fail(true);return}
   m.addControl(new maplibre.NavigationControl({showCompass:false}),'bottom-right')
   m.on('error',e=>{if(!m.isStyleLoaded()&&!e.tile)fail(true)})
   m.on('idle',()=>{if(m.isStyleLoaded())fail(false)})
   m.on('moveend',()=>{
     const {lat,lng}=m.getCenter()
     move(old=>Math.abs(old.lat-lat)+Math.abs(old.lon-lng)<.00001?old:{lat,lon:lng})
     redraw(x=>x+1)
   })
   const resize=new ResizeObserver(()=>m.resize())
   resize.observe(el.current)
   const observer=new MutationObserver(()=>m.setStyle(style()))
   observer.observe(document.documentElement,{attributes:true,attributeFilter:['data-appearance']})
   return()=>{observer.disconnect();resize.disconnect();m.remove();map.current=null}
 },[])
 useEffect(()=>{if(focus)map.current?.jumpTo({center:[focus.lon,focus.lat],zoom:15})},[focus])
 useEffect(()=>{
   const m=map.current
   if(!m)return
   const groups=[]
   for(const v of venues){
     const at=[v.lon,v.lat],point=m.project(at)
     const group=m.getZoom()<19&&groups.find(g=>point.dist(g.point)<40)
     if(group) group.items.push(v)
     else groups.push({at,point,items:[v]})
   }
   pins.current=groups.map(({at,items})=>{
     const node=document.createElement('button'),cluster=items.length>1
     const active=items.some(v=>Object.values(v.counts).some(Boolean))
     node.className='pvPin'+(active?' guests':'')+(cluster?' group':'')
     node.title=cluster?items.length+' venues':items[0].name
     node.setAttribute('aria-label',node.title)
     if(cluster)node.textContent=items.length
     node.onclick=e=>{e.stopPropagation();if(cluster)m.easeTo({center:at,zoom:Math.min(19,m.getZoom()+2)});else select(items[0])}
     return new maplibre.Marker({element:node}).setLngLat(at).addTo(m)
   })
   return()=>pins.current.forEach(p=>p.remove())
 },[venues,tick])
 return <><div className="pvMap" ref={el}/>{error&&<p className="pvError" role="status">Map unavailable. Use the venue list.</p>}</>
}
