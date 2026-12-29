import LiveChat,{Introduction,Tabs,useChats} from './LiveChat'
import LiveNotice,{explain} from './LiveNotice'
import artwork from './live-paper.webp'
import LiveProfile from './LiveProfile'
import React,{useEffect,useRef,useState} from 'react'
import {useNavigate} from 'react-router-dom'
import {Maximize2,Minimize2,LocateFixed} from 'lucide-react'
const PlaceMap=React.lazy(()=>import('./PlaceMap'))
import './live.css'
import {request,send} from './api'
const colors={Meet:'#158466',Flirt:'#9851c8',Social:'#2569bd',Groups:'#b75b21',Invitations:'#a0760c',Networking:'#087782'}
function gps(precise=true){
 if(!navigator.geolocation)return Promise.reject(Error("Location is unavailable. Choose a city to explore."))
 return new Promise((ok,no)=>navigator.geolocation.getCurrentPosition(({coords:c})=>{
 if(precise&&c.accuracy>75)return no(Error('Enable precise location and try again.'))
 ok({lat:c.latitude,lon:c.longitude,accuracy:c.accuracy})
 },e=>no(Error(e.code===1?'Allow location access in your browser settings to check in with GPS.':'Location timed out. Move near a window and retry.')),{enableHighAccuracy:precise,maximumAge:precise?0:60000,timeout:precise?14000:8000}))
}
const total=v=>Object.values(v.counts).reduce((a,b)=>a+b,0)
const empty={me:null,people:[]}
export default function Live(){
 const [center,C]=useState(null),[q,Q]=useState(''),[venues,V]=useState([]),[room,R]=useState(empty),[sel,S]=useState(null),[msg,M]=useState(''),[modes,A]=useState(['Meet']),[busy,B]=useState(false),[version,T]=useState(0),[mapKey,K]=useState(0)
 const [cityRetry,retryCities]=useState(0)
 const [city,setCity]=useState(''),[cities,setCities]=useState([]),[finding,locate]=useState(false),[simulate,simulateAt]=useState(false)
 const geoRequest=useRef(0)
 function choose(place){
   geoRequest.current++;locate(false);setCity(place?.city||'');Q('');F(null);V([]);D(false);K(x=>x+1);X(false)
   C(place?{lat:place.lat,lon:place.lon}:null)
 }
 async function near(){
   const attempt=++geoRequest.current
   locate(true)
   try{
     const point=await gps(false)
     if(attempt!==geoRequest.current)return
     if(point.lat<43||point.lat>49||point.lon<20||point.lon>30)throw Error('Live currently covers Romania.')
     choose(point)
   }catch(e){if(attempt===geoRequest.current){locate(false);M('We couldn’t find nearby venues. Choose a Romanian city or enable location and try again.')}}
 }
 const navigate=useNavigate()
 const [expanded,X]=useState(false),[focus,F]=useState(null),[loaded,D]=useState(false)
 const searched=useRef('')
 useEffect(()=>{
   const escape=e=>{if(e.key==='Escape')X(false)}
   window.addEventListener('keydown',escape)
   return()=>window.removeEventListener('keydown',escape)
 },[])
 const generation=useRef(0)
 const [profile,P]=useState(null),[editing,E]=useState(false)
 const chat=useChats(profile?.status==='active'&&!editing,()=>T(x=>x+1))
 const tab=sel?'Explore':chat.tab
 useEffect(()=>{
   if(profile?.status!=='active'||tab!=='Explore')return
   let alive=true
   request('/live/cities').then(data=>{if(alive)setCities(data)}).catch(e=>{if(alive)M(explain(e))})
   if(!center&&!cityRetry)near()
   return()=>{alive=false;geoRequest.current++}
 },[profile,cityRetry,tab])
 async function reloadProfile(){
  generation.current++;R(empty);S(null);E(false);P(null);V([]);D(false);X(false)
  P(await request('/live/profile'));T(x=>x+1)
 }
 useEffect(()=>{let on=true;request('/live/profile').then(p=>{if(on)P(p)}).catch(e=>{if(on)M(explain(e))});return()=>{on=false}},[])
 async function work(fn){if(busy)return;B(true);M('');try{await fn();T(x=>x+1)}catch(e){M(explain(e))}finally{B(false)}}
 useEffect(()=>{
 if(profile?.status!=="active"||editing)return
 let stop=false
 async function refresh(){
 if(document.hidden)return
 const g=++generation.current
 try{
 const room=await request('/live/room')
 if(!stop&&g===generation.current)R(room)
 if(!center||tab!=="Explore")return
 const vs=await request('/live/venues?'+new URLSearchParams({...center,q,city}))
 if(!stop&&g===generation.current){
   V(vs);D(true)
   if(q.trim()&&q!==searched.current&&vs.length)F(vs[0])
   searched.current=q
 }
 }catch(e){if(!stop&&g===generation.current){R(empty);M(explain(e));if(e.status===403){V([]);P(null);X(false);request("/live/profile").then(p=>{if(p.status!=="active")P(p)}).catch(err=>M(err.message))}}}
 }
 const first=setTimeout(refresh,200),ticker=setInterval(refresh,14000)
 function hide(){generation.current++;R(empty);if(!document.hidden)refresh()}
 document.addEventListener('visibilitychange',hide)
 return()=>{stop=true;clearTimeout(first);clearInterval(ticker);document.removeEventListener('visibilitychange',hide)}
 },[tab,city,center,q,version,profile,editing])
 const {me,people}=room
 useEffect(()=>{
 if(!me)return
 const check=room.testing?null:setInterval(async()=>{if(!document.hidden)try{await send('/live/confirm',await gps());T(x=>x+1)}catch{M('Reconfirm your location to stay visible.')}},60000)
 const expiry=setTimeout(()=>{generation.current++;R(empty);T(x=>x+1)},Math.max(0,me.expires*1000-Date.now()))
 return()=>{clearInterval(check);clearTimeout(expiry)}
 },[me?.venue,me?.expires,room.testing])
 const action=(p,kind)=>work(async()=>{
 const note=kind==='report'?prompt('Report and block. What happened?'):''
 if(note===null)return
 await send('/live/action',{kind,target:p.token,note});generation.current++;R(empty)
 })
 const pick=v=>{simulateAt(false);X(false);S(v);M('');window.scrollTo(0,0)}
 const join=e=>{
 e.preventDefault();const inputs=Object.fromEntries(new FormData(e.target))
 if(!inputs.adult)return M('Confirm that you’re 18 or older and agree to be visible before checking in.')
 work(async()=>{await send(simulate?'/live/test-join':'/live/join',{share_instagram:inputs.share==='on',adult:inputs.adult==='on',modes,venue:sel.id,...(simulate?{}:await gps())});generation.current++;R(empty);S(null);chat.navigate("People")})
 }
 if(!profile)return <div className="pv" role="status">{msg||'Loading Live…'}{msg&&<button onClick={()=>work(reloadProfile)}>Retry</button>}</div>
 const approved=profile.status==='active'
 if(editing||!approved)return <div className="pv pvEnroll">
 <LiveNotice message={msg} clear={()=>M('')}/>
 {profile.status==='pending'&&!editing?<article className="pvPending"><img width="92" src={artwork} alt=""/><h2>You're on the list</h2>
 <p>Your Live profile is in review. Once approved, you can explore venues and check in.</p>
 <button className="pvNext" disabled={busy} onClick={()=>work(reloadProfile)}>Check approval</button>
 <button onClick={()=>E(true)}>Edit profile</button></article>:
 <LiveProfile profile={profile} close={()=>approved||profile.status==='pending'?E(false):navigate('/')} refresh={reloadProfile}/>}</div>
 return <div className="pv"><div className="pvBar"><h1>Pruvs Live</h1>
 {me&&<small>{room.testing?'TEST · ':''}{me.name}</small>}</div>
 {!sel&&<Tabs chat={chat} waves={people.filter(p=>p.state==='incoming').length}/>}
 <LiveNotice message={msg} clear={()=>M('')}/>
 {tab==='Chats'?<LiveChat chat={chat} people={people} me={me} error={M}/>:tab==='Profile'?<article className="pvPending"><img className="pvAvatar" src={profile.photo} alt=""/><h2>{profile.nickname}</h2><p>{profile.bio}</p><p>{profile.interests}</p>
 <button onClick={()=>E(true)}>Edit Live profile</button></article>:<>
 {me&&<article><strong>{room.testing?"TEST · ":"● "}{me.name}</strong><p>{me.alias} · {me.modes} · until {new Date(me.expires*1000).toLocaleTimeString()}</p>
 {me.away&&<p>Outside the check-in area. Profiles are hidden. Return within five minutes.</p>}
 <button disabled={busy} onClick={()=>work(async()=>{await send('/live/leave');generation.current++;R(empty);S(null)})}>Leave now</button>
 {room.testing?<p>Venue simulation · visible only to other testers</p>:<button disabled={busy} onClick={()=>work(async()=>{await send('/live/confirm?renew=true',await gps())})}>Reconfirm GPS</button>}
 <button onClick={()=>pick({id:me.venue,name:me.name})}>Change availability</button></article>}
 {sel?<form noValidate onSubmit={join}><small>CONFIRM YOUR VENUE</small><h2>{sel.name}</h2><p>{sel.address} {sel.city}</p>
 <div className="pvPreview"><img className="pvAvatar" src={profile?.photo} alt=""/><strong>{profile?.nickname}</strong></div>
 {profile?.instagram&&<label><input type="checkbox" name="share"/> Share @{profile.instagram} after mutual waves during this session</label>}
 {profile.test_location&&<fieldset className="pvLocation"><legend>Check-in location</legend>
 <label><input type="radio" name="location" checked={!simulate} onChange={()=>simulateAt(false)}/> My GPS position</label>
 <label><input type="radio" name="location" checked={simulate} onChange={()=>simulateAt(true)}/> Venue location · staging test</label>
 {simulate&&<p>No GPS needed. Only simulated guests at this venue can see you. This replaces any current check-in.</p>}</fieldset>}
 <p>Pick up to three. The first is your public count.</p>
 {Object.keys(colors).map(m=><button type="button" key={m} aria-pressed={modes.includes(m)} onClick={()=>A(modes.includes(m)?modes.filter(v=>v!==m):[...modes,m].slice(0,3))}>{modes.includes(m)?modes.indexOf(m)+1+' · ':''}{m}</button>)}
 {!simulate&&<p>Only other people checked in here can see your photo, age, nickname, public details and intentions. A new check-in replaces your session and resets connections.</p>}
 <p>Visible for up to one hour, including while locked. {!simulate&&'Reconfirm to extend up to three hours.'} Leave manually when departing.</p>
 <label><input required name="adult" type="checkbox"/> I am 18+ and agree to be visible here.</label>
 <div><button className="pvNext" disabled={busy||!modes.length}>{simulate?'Start test check-in':'Go Live'}</button><button type="button" onClick={()=>S(null)}>Cancel</button></div></form>:<>
 {tab==='People'?(me?<section><h2>Here with you</h2>{!people.length&&<p>No other visible participants here.</p>}
 {people.map(p=><article key={p.token}><img className="pvAvatar" loading="lazy" alt="" src={p.photo}/><strong>{p.alias} · {p.age}</strong> {p.gender}<p>{p.bio} {p.languages}</p> · {p.modes}<p>{p.interests}</p>
 {p.state==='connected'&&p.ig&&<a href={'https://www.instagram.com/'+p.ig+'/'} rel="noreferrer" target="_blank">@{p.ig} ↗</a>}
 <Introduction person={p} chat={chat} work={work}/>
 {p.state==='incoming'&&<button onClick={()=>action(p,'decline')}>Decline</button>}
 <button onClick={()=>action(p,'block')}>Block</button><button onClick={()=>action(p,'report')}>Report</button></article>)}</section>:<article className="pvPending"><h2>Meet people here</h2><p>Check in at a venue to discover guests with a compatible status.</p><button onClick={()=>chat.navigate('Explore')}>Explore venues</button></article>):<>
 <div className="pvArea">
 {!cities.length&&<button type="button" onClick={()=>retryCities(v=>v+1)}>Reload cities</button>}
 <select aria-label="City"  value={city} onChange={e=>choose(cities.find(c=>c.city===e.target.value))}>
 <option value="">{finding?'Finding your location…':center&&!city?'Near me':'Choose a city'}</option>
 {cities.map(c=><option key={c.city} value={c.city}>{c.city} · {c.venues}</option>)}</select>
 <button disabled={finding} onClick={near}><LocateFixed size={18}/> Near me</button></div>
 {!center?<article className="pvPending"><img width="80" src={artwork} alt=""/><h2>{finding?'Looking nearby…':'Where are you heading?'}</h2><p>Select a city to browse without sharing your location.</p></article>:
 <div className={'pvExplore'+(expanded?' pvExpanded':'')}>
 <div className="pvCanvas">
 <React.Suspense fallback={<p>Loading map…</p>}><PlaceMap key={mapKey} initial={center} focus={focus} venues={venues} select={pick} move={C}/></React.Suspense>
 <div className="pvTools"><input type="search" aria-label="Search venues" value={q} maxLength={100} onChange={e=>Q(e.target.value)} placeholder="Venue or category"/>
 <button aria-label={expanded?'Exit full screen':'Full screen'} onClick={()=>X(!expanded)}>{expanded?<Minimize2 size={20}/>:<Maximize2 size={20}/>}</button></div></div>
 <div className="pvList"><strong>Venues · {venues.length}</strong><p>Green markers show active guests. Numbers group nearby venues.</p>
 {loaded&&!venues.length&&<p>No venues found.</p>}
 <details><summary>Missing venue? Suggest a public location</summary><p>Your current coordinates will be saved as the proposed venue for admin review.</p><button onClick={()=>work(async()=>{const name=prompt('Venue name');if(!name)return;const categories=prompt('Category');if(!categories)return;await send('/live/suggest',{name,categories,...await gps()});M('Sent for review.')})}>Suggest here</button></details>
 {venues.map(v=><button key={v.id} className="pvRow" onClick={()=>pick(v)}><strong>{v.name}</strong><small>{v.city} · {v.categories}</small>{total(v)?Object.entries(v.counts).map(([m,n])=><span key={m} style={{color:colors[m]}}>{m} {n}　</span>):'0 active'}</button>)}</div></div>}</>}</>}</>}</div>
}
