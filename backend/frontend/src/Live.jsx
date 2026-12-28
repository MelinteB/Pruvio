import React,{useEffect,useRef,useState} from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import './live.css'
import {request,send} from './api'
const colors={Meet:'#158466',Flirt:'#9851c8',Social:'#2569bd',Groups:'#b75b21',Invitations:'#a0760c',Networking:'#087782'}
function gps(){
 return new Promise((ok,no)=>navigator.geolocation.getCurrentPosition(({coords:c})=>{
 if(c.accuracy>75)return no(Error('Enable precise location and try again.'))
 ok({lat:c.latitude,lon:c.longitude,accuracy:c.accuracy})
 },()=>no(Error('Allow precise location for check-in.')),{enableHighAccuracy:true,maximumAge:0,timeout:14000}))
}
const total=v=>Object.values(v.counts).reduce((a,b)=>a+b,0)
function PlaceMap({venues,select,move,initial}){
 const el=useRef(),map=useRef(),pins=useRef()
 useEffect(()=>{
 const m=map.current=L.map(el.current).setView([initial.lat,initial.lon],15)
 L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://openstreetmap.org/copyright">OpenStreetMap contributors</a>'}).addTo(m)
 pins.current=L.layerGroup().addTo(m)
 m.on('moveend',()=>{let {lat,lng}=m.getCenter();move({lat,lon:lng})})
 return()=>m.remove()
 },[])
 useEffect(()=>{
 pins.current.clearLayers()
 for(const v of [...venues].sort((a,b)=>total(a)-total(b))){
 const marker=L.circleMarker([v.lat,v.lon],{radius:total(v)?14:6,color:'#fff',weight:2,fillColor:total(v)?'#128067':'#6752bd',fillOpacity:1}).addTo(pins.current)
 const label=document.createElement('span');label.textContent=v.name+' · '+total(v)
 marker.bindTooltip(label).on('click',()=>select(v))
 }
 },[venues])
 return <div ref={el} style={{height:260,isolation:'isolate',borderRadius:18}}/>
}
const empty={me:null,people:[]}
export default function Live(){
 const [center,C]=useState({lat:44.435,lon:26.10}),[q,Q]=useState(''),[venues,V]=useState([]),[room,R]=useState(empty),[sel,S]=useState(null),[msg,M]=useState(''),[modes,A]=useState(['Meet']),[busy,B]=useState(false),[version,T]=useState(0),[mapKey,K]=useState(0)
 const generation=useRef(0)
 async function work(fn){if(busy)return;B(true);M('');try{await fn();T(x=>x+1)}catch(e){M(e.message)}finally{B(false)}}
 useEffect(()=>{
 let stop=false
 async function refresh(){
 if(document.hidden)return
 const g=++generation.current
 try{
 const room=await request('/live/room')
 if(!stop&&g===generation.current)R(room)
 const vs=await request('/live/venues?'+new URLSearchParams({...center,q}))
 if(!stop&&g===generation.current)V(vs)
 }catch(e){if(!stop&&g===generation.current){R(empty);M(e.message)}}
 }
 const first=setTimeout(refresh,200),ticker=setInterval(refresh,14000)
 function hide(){generation.current++;R(empty);if(!document.hidden)refresh()}
 document.addEventListener('visibilitychange',hide)
 return()=>{stop=true;clearTimeout(first);clearInterval(ticker);document.removeEventListener('visibilitychange',hide)}
 },[center,q,version])
 const {me,people}=room
 useEffect(()=>{
 if(!me)return
 const check=setInterval(async()=>{if(!document.hidden)try{await send('/live/confirm',await gps());T(x=>x+1)}catch{M('Reconfirm your location to stay visible.')}},60000)
 const expiry=setTimeout(()=>{generation.current++;R(empty);T(x=>x+1)},Math.max(0,me.expires*1000-Date.now()))
 return()=>{clearInterval(check);clearTimeout(expiry)}
 },[me?.venue,me?.expires])
 const action=(p,kind)=>work(async()=>{
 const note=kind==='report'?prompt('Report and block. What happened?'):''
 if(note===null)return
 await send('/live/action',{kind,target:p.token,note});generation.current++;R(empty)
 })
 const pick=v=>{S(v);M('');window.scrollTo(0,0)}
 const join=e=>{
 e.preventDefault();const inputs=Object.fromEntries(new FormData(e.target))
 work(async()=>{await send('/live/join',{...inputs,adult:inputs.adult==='on',modes,venue:sel.id,...await gps()});generation.current++;R(empty);S(null)})
 }
 return <div className="pv"><header><small>ROMANIA　 /　18+ BETA</small><h1>Pruvs Live</h1></header>
 {msg&&<p role="status">{msg}</p>}
 {me&&<article><strong>● {me.name}</strong><p>{me.alias} · {me.modes} · until {new Date(me.expires*1000).toLocaleTimeString()}</p>
 {me.away&&<p>Outside the check-in area. Profiles are hidden. Return within five minutes.</p>}
 <button disabled={busy} onClick={()=>work(async()=>{await send('/live/leave');generation.current++;R(empty);S(null)})}>Leave now</button>
 <button disabled={busy} onClick={()=>work(async()=>{await send('/live/confirm?renew=true',await gps())})}>Reconfirm GPS</button>
 <button onClick={()=>pick({id:me.venue,name:me.name})}>Change availability</button></article>}
 {sel?<form onSubmit={join}><small>CONFIRM YOUR VENUE</small><h2>{sel.name}</h2><p>{sel.address} {sel.city}</p>
 <input required name="alias" placeholder="Live nickname" minLength={2} maxLength={32} defaultValue={me?.alias||''}/>
 <input name="interests" placeholder="Interests · optional" maxLength={100}/>
 <input name="ig" placeholder="Instagram without @ · optional" pattern="[A-Za-z0-9._]{1,30}"/>
 <p>Pick up to three. The first is your public count.</p>
 {Object.keys(colors).map(m=><button type="button" key={m} aria-pressed={modes.includes(m)} onClick={()=>A(modes.includes(m)?modes.filter(v=>v!==m):[...modes,m].slice(0,3))}>{modes.includes(m)?modes.indexOf(m)+1+' · ':''}{m}</button>)}
 <p>Only other people checked in here can see your nickname, interests and intentions. Waving back shares any Instagram handles you entered. A new check-in replaces your session and resets connections.</p>
 <p>Visible for up to one hour, including while locked. Reconfirm to extend up to three hours. Leave manually when departing.</p>
 <label><input required name="adult" type="checkbox"/> I am 18+ and agree to be visible here.</label>
 <div><button disabled={busy||!modes.length}>Go Live</button><button type="button" onClick={()=>S(null)}>Cancel</button></div></form>:<>
 {me&&<section><h2>Here with you</h2>{!people.length&&<p>No other visible participants here.</p>}
 {people.map(p=><article key={p.token}><strong>{p.alias}</strong> · {p.modes}<p>{p.interests}</p>
 {p.state==='connected'?(p.ig?<a href={'https://www.instagram.com/'+p.ig+'/'} rel="noreferrer" target="_blank">@{p.ig} ↗</a>:'Connected'):p.state==='new'||p.state==='incoming'?<button onClick={()=>action(p,'wave')}>{p.state==='incoming'?'Accept wave':'Wave'}</button>:p.state}
 {p.state==='incoming'&&<button onClick={()=>action(p,'decline')}>Decline</button>}
 <button onClick={()=>action(p,'block')}>Block</button><button onClick={()=>action(p,'report')}>Report</button></article>)}</section>}
 <div><input value={q} maxLength={100} onChange={e=>Q(e.target.value)} placeholder="Search venue, city or category"/><button disabled={busy} onClick={()=>work(async()=>{const {lat,lon}=await gps();C({lat,lon});Q('');K(x=>x+1)})}>◎ Near me</button></div>
 <PlaceMap key={mapKey} initial={center} venues={venues} select={pick} move={C}/>
 <p>Green markers have active guests. Move the map to explore nearby venues.</p>
 <details><summary>Missing venue? Suggest a public location</summary><p>Your current coordinates will be saved as the proposed venue for admin review.</p><button onClick={()=>work(async()=>{const name=prompt('Venue name');if(!name)return;const categories=prompt('Category');if(!categories)return;await send('/live/suggest',{name,categories,...await gps()});M('Sent for review.')})}>Suggest here</button></details>
 {venues.map(v=><button key={v.id} className="pvRow" onClick={()=>pick(v)}><strong>{v.name}</strong><small>{v.city} · {v.categories}</small>{total(v)?Object.entries(v.counts).map(([m,n])=><span key={m} style={{color:colors[m]}}>{m} {n}　</span>):'0 active'}</button>)}</>}</div>
}
