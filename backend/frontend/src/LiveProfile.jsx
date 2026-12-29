import React,{useState} from 'react'
import {send} from './api'

async function portrait(file){
 if(!file || file.size>12000000 || !['image/jpeg','image/webp','image/png'].includes(file.type))
   throw Error('Choose a JPG, PNG or WebP under 12 MB.')
 const url=URL.createObjectURL(file)
 try{
  const img=new Image()
  img.src=url
  await img.decode()
  const w=img.naturalWidth,h=img.naturalHeight,s=Math.min(w,h)
  if(s<128)throw Error('Use a photo at least 128 pixels across.')
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=512
  canvas.getContext('2d').drawImage(img,(w-s)/2,(h-s)/2,s,s,0,0,512,512)
  return canvas.toDataURL('image/jpeg',.84)
 }finally{URL.revokeObjectURL(url)}
}

const genders=['Woman','Man','Nonbinary','Other']
export default function LiveProfile({profile:p,close,refresh}){
 const [photo,photoSet]=useState(''),[name,N]=useState(p.nickname||''),[msg,M]=useState(''),[busy,B]=useState(false)
 const [gender,G]=useState(p.gender||''),[seek,S]=useState(p.seeking||''),[bio,D]=useState(p.bio||'')
 const [dob,A]=useState(p.birth||'')
 const [ig,I]=useState(p.instagram||''),[consent,C]=useState(false),[link,L]=useState(null),[preview,V]=useState('')
 const username=ig.trim().replace(/^@/,'')
 const connect=step=>task(async()=>{
   const r=await send('/live/instagram/'+step,{username,consent})
   L(step==='start'?r:null);V(r.photo||'')
 })
 const date=new Date(dob+'T00:00:00'),today=new Date()
 const age=today.getFullYear()-date.getFullYear()-Number(today.getMonth()<date.getMonth()||(today.getMonth()===date.getMonth()&&today.getDate()<date.getDate()))
 async function task(fn){B(true);M('');try{await fn()}catch(e){M(e.message)}finally{B(false)}}
 function save(e){
  e.preventDefault()
  const f=Object.fromEntries(new FormData(e.target))
  task(async()=>{
   await send('/live/profile',{...f,nickname:name,birth:dob,gender,seeking:seek,bio,photo,
    instagram:f.instagram.trim().replace(/^@/,''),consent:f.consent==='on',
    preferences_consent:f.preferences_consent==='on',show_gender:!!gender&&f.show_gender==='on'})
   await refresh()
  })
 }
 return <form className="liveProfile" onSubmit={save}>
 <small>LIVE PROFILE · 18+</small><h2>{p.status==='new'?'Introduce yourself':'Your Live profile'}</h2>
 <p>Email {p.email_verified?'verified':'verification needed'} · Mobile ending {p.phone_end||'—'} {p.phone_verified?'verified':'· manual check required'}</p>
 {!p.eligible&&<p>Verify your email and add a mobile number with country code in <a href="/account">Core Account</a>.</p>}
 {p.status==='rejected'&&<p>Profile declined. Review your photo and details before resubmitting.</p>}
 {p.status==='pending'&&<p>Review in progress. The map unlocks after approval.</p>}
 <article className="pvPreview">{(photo||p.photo)&&<img className="pvAvatar" src={photo||p.photo} alt="Your Live preview"/>}
 <div><small>PUBLIC PREVIEW</small><h3>{name||'Your nickname'} {age>=18&&age<=120?'· '+age:''}</h3>{bio}</div></article>
 <label>Profile picture · square crop<input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={e=>{const file=e.target.files[0];if(file)task(async()=>photoSet(await portrait(file)))}}/></label>
 <label>Instagram ID · optional<input name="instagram" value={ig} disabled={busy} onChange={e=>{I(e.target.value);L(null);C(false);V('')}} placeholder="@username" maxLength={31}/></label>
 <small>Only share your handle after a mutual wave if you opt in at check-in.</small>
 {p.instagram_available&&username?<section>
 <label><input type="checkbox" disabled={busy} checked={consent} onChange={e=>{C(e.target.checked);V('');L(null)}}/> I allow Pruvs to check my Instagram username and retrieve my profile photo once for preview.</label>
 {consent&&<button type="button" disabled={busy} onClick={()=>connect('start')}>{link?'New code':'Connect Instagram'}</button>}
 {link&&<div>Send <strong>{link.code}</strong> from @{username} to <a target="_blank" rel="noreferrer" href={'https://ig.me/m/'+link.account}>@{link.account}</a> within 10 minutes.
 <button type="button" onClick={()=>task(()=>navigator.clipboard.writeText(link.code))}>Copy code</button>
 <button type="button" disabled={busy} onClick={()=>connect('preview')}>Check message</button></div>}
 {preview&&<div><img className="pvAvatar" alt="Instagram preview" src={preview}/><button type="button" onClick={()=>{photoSet(preview);V('');C(false)}}>Use this photo</button></div>}
 </section>:!p.instagram_available&&<p>Instagram photo import is unavailable. Choose a picture from your device.</p>}
 <label>Nickname<input value={name} onChange={e=>N(e.target.value)} required minLength={2} maxLength={32}/></label>
 <label>Date of birth · only your age is shown<input type="date" required value={dob} onChange={e=>A(e.target.value)}/></label>
 <details open={!!bio}><summary>About you · optional</summary>
 <label>Short bio<input value={bio} onChange={e=>D(e.target.value)} maxLength={180}/></label>
 <label>Interests<input name="interests" defaultValue={p.interests} maxLength={100}/></label>
 <label>Languages<input name="languages" defaultValue={p.languages} maxLength={80}/></label>
 </details>
 <details><summary>Gender and meeting preferences · optional</summary>
 <label>Gender<select value={gender} onChange={e=>G(e.target.value)}><option value="">Prefer not to say</option>{genders.map(x=><option key={x}>{x}</option>)}</select></label>
 {gender&&<label><input name="show_gender" type="checkbox" defaultChecked={p.show_gender}/> Show gender on profile</label>}
 <label>Open to meeting<select value={seek} onChange={e=>S(e.target.value)}><option value="">Everyone</option>{genders.map(x=><option key={x}>{x}</option>)}</select></label>
 <label>Minimum age<input name="min_age" type="number" required min={18} max={120} defaultValue={p.min_age||18}/></label>
 <label>Maximum age<input name="max_age" type="number" required min={18} max={120} defaultValue={p.max_age||120}/></label>
 <p>Both people's filters must match. Your meeting preferences stay private.</p>
 </details>
 {(gender||seek)&&<label><input type="checkbox" required name="preferences_consent"/> I agree to the use of these optional details for matching. I can remove them at any time.</label>}
 <p>Platform reviewers check your profile, age and mobile ownership. Do not upload identity documents. Saving ends your check-in and starts a new review.</p>
 <label><input required name="consent" type="checkbox"/> I am 18+ and accept the <a href="/terms" target="_blank" rel="noreferrer">terms</a> and <a href="/privacy" target="_blank" rel="noreferrer">privacy policy</a>. I agree to Live storing my details, contacting me for verification and displaying my photo, age and public profile to eligible guests at my venue while checked in.</label>
 {msg&&<p role="alert">{msg}</p>}
 <button disabled={busy||!p.eligible||!(photo||p.photo)}>Submit for review</button>
 <button type="button" disabled={busy} onClick={close}>Cancel</button>
 {p.status!=='new'&&<button type="button" disabled={busy} onClick={()=>{if(confirm('Delete your Live profile and end check-in? Core stays active. Safety reports and blocks remain.'))task(async()=>{await send('/live/profile/delete');await refresh()})}}>Delete Live profile</button>}
 </form>
}
