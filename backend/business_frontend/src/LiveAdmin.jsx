import React,{useEffect,useState} from "react"

const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
async function call(path,token,method='GET',body){
 const res=await fetch(API+path,{method,cache:'no-store',headers:{
  Authorization:'Bearer '+token,Accept:'application/json',
  ...(body===undefined?{}:{'Content-Type':'application/json'})
 },...(body===undefined?{}:{body:JSON.stringify(body)})});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:(data.detail?.message||'Review request failed'));
 return data;
}
const path='/v1/admin/live'
const blank={name:'',city:'',address:'',categories:'',status:'review',radius:75,lat:null,lon:null,notes:'',merchant:'',instagram:''}
export default function LiveAdmin({token}){
 const [edit,E]=useState(null),[q,Q]=useState(''),[status,S]=useState('review'),[offset,O]=useState(0),[data,D]=useState({venues:[],reports:[]}),[msg,M]=useState(''),[tick,T]=useState(0)
 useEffect(()=>{let on=true;const id=setTimeout(()=>call(path+'?'+new URLSearchParams({q,status,offset}),token).then(d=>on&&D(d)).catch(e=>on&&M(e.message)),240);return()=>{on=false;clearTimeout(id)}},[q,status,offset,tick])
 async function change(url,body){try{await call(path+url,token,'POST',body);T(x=>x+1);E(null);M('Saved')}catch(e){M(e.message)}}
 const [flags,showFlags]=useState(null)
 async function moderation(flag,close=false){
  try{
   if(flag)await call(path+'/chat-flags?id='+encodeURIComponent(flag.id)+'&close='+close,token,'POST',{})
   showFlags(await call(path+'/chat-flags',token))
  }catch(e){M(e.message)}
 }
 const [queue,setQueue]=useState(null)
 async function review(item,approve){
  try{
   if(item){
    if(approve&&!confirm('I independently verified this person is 18+, checked phone ownership and reviewed the photo and public text. Approve this version?'))return
    await call(path+'/profiles',token,'POST',{revision:item.revision,approve,adult_checked:approve,photo_checked:approve,phone_checked:approve})
    M(approve?'Profile approved':'Profile declined')
   }
   setQueue(await call(path+'/profiles',token))
  }catch(e){M(e.message);setQueue(null)}
 }
 return <section><h1>Live venues</h1>
 <button onClick={()=>flags?showFlags(null):moderation()}>{flags?'Hide chat reports':'Review chat reports'}</button>
 {flags&&<section><h2>Conversation reports</h2>{!flags.length&&<p>No open reports.</p>}
 {flags.map(f=><article key={f.id}><strong>{f.category} · Account {f.subject}</strong>
 <p>{f.reason}</p><blockquote>{f.evidence}</blockquote>
 <button onClick={()=>moderation(f)}>Resolve</button>
 {f.category==='group'&&<button onClick={()=>confirm('Close this group and remove its chat?')&&moderation(f,true)}>Close group</button>}
 <button onClick={()=>confirm('Suspend this Live account?')&&change('/moderate?uid='+f.subject+'&suspend=true',{})}>Suspend Live</button>
 </article>)}</section>}
 <button onClick={()=>queue?setQueue(null):review()}> {queue?'Close reviews':'Review Live profiles'} </button>
 {queue&&<section><h2>Profile activation · 18+</h2>
 <p>Verify age independently and confirm control of unverified numbers through an approved channel. Never collect ID images here. Only approve appropriate photos and public details. Up to 12 requests shown.</p>
 {!queue.length&&<p>No pending applications.</p>}
 {queue.map(p=><article key={p.revision} style={{padding:18,borderBottom:'1px solid #8791a544'}}>
 <img alt="Submitted portrait" src={p.photo} width="120" height="120" style={{borderRadius:18}}/>
 <h3>{p.nickname} · {p.age}</h3><p>{p.bio} · {p.languages} · {p.interests}</p>
 <p>Mobile · {p.phone}</p>
 <button onClick={()=>review(p,true)}>Approve after checks</button> <button onClick={()=>review(p,false)}>Decline</button>
 </article>)}</section>}<p>Romania · © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · 27 Dec 2026</p>
 {msg&&<p role="status">{msg}</p>}
 {edit?<form style={{display:'grid',gap:12,maxWidth:600}} onSubmit={e=>{e.preventDefault();change('',edit)}}>
 <strong>{edit.id||'Add a venue'}</strong>
 {Object.keys(blank).map(k=><label key={k} style={{display:'grid',gap:5}}>{({lat:'Latitude',lon:'Longitude',merchant:'Merchant reference',radius:'Check-in radius (m)',categories:'Categories (comma separated)'})[k]||k.toUpperCase()}
 {k==='status'?<select value={edit.status} onChange={e=>E({...edit,status:e.target.value})}>{['active','review','seasonal','closed','merged'].map(x=><option key={x}>{x}</option>)}</select>:k==='notes'?<textarea rows="4" value={edit.notes} onChange={e=>E({...edit,notes:e.target.value})}/>:<input type={['lat','lon','radius'].includes(k)?'number':'text'} step="any" value={edit[k]??''} onChange={e=>E({...edit,[k]:e.target.type==='number'?(e.target.value===''?null:Number(e.target.value)):e.target.value})}/>}</label>)}
 {edit.lat&&edit.lon?<a target="_blank" rel="noreferrer" href={'https://www.openstreetmap.org/?mlat='+edit.lat+'&mlon='+edit.lon}>Check map ↗</a>:null}
 <small>Verify public access and location before activation. Saving ends existing check-ins here.</small><button>Save venue</button><button type="button" onClick={()=>E(null)}>Cancel</button></form>:<>
 <details><summary>Live reports ({data.reports.length})</summary>{data.reports.map(r=><p key={r.actor+':'+r.target}>Account {r.target} · {r.note} <button onClick={()=>change('/moderate?uid='+r.target+'&suspend='+!r.suspended,{})}>{r.suspended?'Restore':'Suspend Live'}</button></p>)}</details>
 <div style={{display:'flex',gap:10,flexWrap:'wrap',margin:'20px 0'}}><input placeholder="Venue, city or category" value={q} onChange={e=>{Q(e.target.value);O(0)}}/><select value={status} onChange={e=>{S(e.target.value);O(0)}}><option value="">All statuses</option>{['review','active','seasonal','merged','closed'].map(x=><option key={x}>{x}</option>)}</select><button onClick={()=>E(blank)}>+ Add venue</button></div>
 <p>{data.count} venues · Page {offset/40+1}</p>
 {data.venues.map(v=><div key={v.id} style={{padding:'14px 0',borderBottom:'1px solid #8791a544'}}><button style={{float:'right'}} onClick={()=>{M('');E(v);window.scrollTo(0,0)}}>Edit</button><strong>{v.name||v.id}</strong> · {v.city} · {v.status}<br/>{v.categories} · {v.address}<div style={{overflowWrap:'anywhere'}}><small>{v.notes}</small></div></div>)}
 <button disabled={!offset} onClick={()=>O(offset-40)}>Previous</button> <button disabled={offset+40>=data.count} onClick={()=>O(offset+40)}>Next</button></>}</section>
}
