import LiveNotice,{explain} from './LiveNotice'
import artwork from './live-paper.webp'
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
 async function task(fn){B(true);M('');try{await fn()}catch(e){M(explain(e))}finally{B(false)}}
 const [step,go]=useState(0),[photos,setPhotos]=useState([]),[allowed,allow]=useState(false)
 const titles=['Your basics','Your photo','Make it yours','Review & join']
 const change=i=>{go(i);window.scrollTo(0,0)}
 function save(e){
  e.preventDefault()
  const f=Object.fromEntries(new FormData(e.target))
  if(step===0){
    if(!p.eligible)return M('Verify your email and add your phone number in Account before continuing.')
    if(!/^[\p{L}\p{N} .'-]{2,32}$/u.test(name.trim()))return M('Use 2–32 letters, numbers, spaces, periods, apostrophes or hyphens for your nickname.')
    if(!Number.isFinite(age)||age<18||age>120)return M('Enter your date of birth. Pruvs Live is for adults aged 18 or older.')
  }
  if(step===1){
    if(!photo&&!p.photo)return M('Choose a photo so guests can recognise you at the venue.')
    if(username&&(!/^[a-zA-Z0-9._]{1,30}$/.test(username)||username.includes('..')||/^\.|\.$/.test(username)))return M('Use your Instagram username, for example @alex. Leave out links and spaces.')
  }
  if(step===2){
    if(+f.min_age<18||+f.max_age>120||+f.min_age>+f.max_age||!Number.isInteger(+f.min_age)||!Number.isInteger(+f.max_age))return M('Choose ages from 18 to 120. Choose the younger age first.')
    if((gender||seek)&&!f.preferences_consent)return M('Agree to matching or remove your gender and meeting preferences.')
  }
  if(step<3)return change(step+1)
  if(!f.consent)return M('Read the terms and select the consent box before submitting your profile.')
  task(async()=>{
   await send('/live/profile',{...f,nickname:name,birth:dob,gender,seeking:seek,bio,photo,
    instagram:f.instagram.trim().replace(/^@/,''),consent:f.consent==='on',
    preferences_consent:f.preferences_consent==='on',show_gender:!!gender&&f.show_gender==='on'})
   await refresh()
  })
 }

 return <form className="liveProfile" noValidate onSubmit={save}>
 <div className="pvTitle"><div><small>PRUVS LIVE　 /　18+</small><h2>{titles[step]}</h2></div><img src={artwork} alt=""/></div>
 <ol className="pvSteps">{['Basics','Photo','About','Review'].map((title,i)=><li key={title} className={i<=step?'done':''} aria-current={i===step?'step':undefined}>{title}</li>)}</ol>
 <section hidden={step!==0}>
 <p>Choose how people at your venue will see you.</p>
 {p.status==='rejected'&&<p>Profile declined. Review your photo and details before resubmitting.</p>}
 {!p.eligible&&<p>Verify your email and add a mobile number with country code in <a href="/account">Account</a>.</p>}
 <label>Nickname<input value={name} onChange={e=>N(e.target.value)} required minLength={2} maxLength={32}/></label>
 <label>Date of birth · only your age is shown<input type="date" required value={dob} onChange={e=>A(e.target.value)}/></label>

 <small>Email {p.email_verified?'verified':'unverified'} · Phone ending {p.phone_end||'—'} {p.phone_verified?'verified':'· checked during review'}</small>
 </section>
 <section hidden={step!==1}>
 <div className="pvPreview">{photo||p.photo?<img className="pvAvatar" src={photo||p.photo} alt="Your Live preview"/>:<span className="pvInitial">{name.slice(0,1)}</span>}<strong>{name} · {age}</strong></div>
 <label>Choose a portrait<input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={e=>{const file=e.target.files[0];e.target.value='';if(file)task(async()=>photoSet(await portrait(file)))}}/></label>
 <label>Instagram ID · optional<input name="instagram" value={ig} disabled={busy} onChange={e=>{I(e.target.value);L(null);C(false);V('')}} placeholder="@username" maxLength={31}/></label>
 <small>Only share your handle after a mutual wave if you opt in at check-in.</small>
 {p.instagram_available&&username?<section>
 <label><input type="checkbox" disabled={busy} checked={consent} onChange={e=>{C(e.target.checked);V('');L(null)}}/> I allow Pruvs to check my Instagram username and retrieve my profile photo once for preview.</label>
 {consent&&<button type="button" disabled={busy} onClick={()=>connect('start')}>{link?'New code':'Connect Instagram'}</button>}
 {link&&<div>Send <strong>{link.code}</strong> from @{username} to <a target="_blank" rel="noreferrer" href={'https://ig.me/m/'+link.account}>@{link.account}</a> within 10 minutes.
 <button type="button" onClick={()=>task(async()=>{await navigator.clipboard.writeText(link.code);M('Code copied.')})}>Copy code</button>
 <button type="button" disabled={busy} onClick={()=>connect('preview')}>Check message</button></div>}
 {preview&&<div><img className="pvAvatar" alt="Instagram preview" src={preview}/><button type="button" onClick={()=>{photoSet(preview);V('');C(false)}}>Use this photo</button></div>}
 </section>:null}
 <details><summary>Import from my Instagram account</summary>
 <p>In <a href="https://accountscenter.instagram.com/info_and_permissions/" target="_blank" rel="noreferrer">Accounts Center</a>, export your Instagram profile to this device. Choose the ZIP below or select an extracted photo above.</p>
 <label><input type="checkbox" checked={allowed} disabled={busy} onChange={e=>{allow(e.target.checked);setPhotos([])}}/> Read profile photos on this device. Only the photo I choose will be sent for review.</label>
 {allowed&&<label>Instagram ZIP<input type="file" accept=".zip,application/zip" disabled={busy} onChange={e=>{
 const file=e.target.files[0];e.target.value=''
 if(file)task(async()=>{setPhotos([]);const {profilePhotos}=await import('./instagramArchive')
 try{setPhotos(await profilePhotos(file,portrait))}catch(err){throw Error(/^(No usable|Choose a smaller|Too many)/.test(err.message)?err.message:'Cannot open this file. Select the original Instagram ZIP or choose an extracted profile photo.')}})
 }}/></label>}
 {photos.map((src,i)=><button type="button" key={i} onClick={()=>{photoSet(src);setPhotos([]);allow(false)}}><img src={src} className="pvAvatar" alt="Instagram profile"/>Use this photo</button>)}
 </details></section>
 <section hidden={step!==2}>
 <p>Add a little about yourself or continue without these details.</p>
 <label>Short bio<input value={bio} onChange={e=>D(e.target.value)} maxLength={180}/></label>
 <label>Interests<input name="interests" defaultValue={p.interests} maxLength={100}/></label>
 <label>Languages<input name="languages" defaultValue={p.languages} maxLength={80}/></label>

 <details><summary>Gender and meeting preferences · optional</summary>
 <label>Gender<select value={gender} onChange={e=>G(e.target.value)}><option value="">Prefer not to say</option>{genders.map(x=><option key={x}>{x}</option>)}</select></label>
 {gender&&<label><input name="show_gender" type="checkbox" defaultChecked={p.show_gender}/> Show gender on profile</label>}
 <label>Open to meeting<select value={seek} onChange={e=>S(e.target.value)}><option value="">Everyone</option>{genders.map(x=><option key={x}>{x}</option>)}</select></label>
 <label>Minimum age<input name="min_age" type="number" required min={18} max={120} defaultValue={p.min_age||18}/></label>
 <label>Maximum age<input name="max_age" type="number" required min={18} max={120} defaultValue={p.max_age||120}/></label>
 <p>Both people's filters must match. Your meeting preferences stay private.</p>
 </details>
 {(gender||seek)&&<label><input type="checkbox" required name="preferences_consent"/> I agree to the use of these optional details for matching. I can remove them at any time.</label>}

 </section>
 <section hidden={step!==3}>
 <article className="pvPreview"><img className="pvAvatar" src={photo||p.photo||undefined} alt=""/><div><strong>{name} · {age}</strong><p>{bio}</p></div></article>
 <p>After approval, explore venues by city or nearby. Only eligible guests checked in with you can see your profile.</p>
 <p>Platform reviewers check your profile, age and mobile ownership. Do not upload identity documents. Saving ends your check-in and starts a new review.</p>
 <label><input required name="consent" type="checkbox"/> I am 18+ and accept the <a href="/terms" target="_blank" rel="noreferrer">terms</a> and <a href="/privacy" target="_blank" rel="noreferrer">privacy policy</a>. I agree to Live storing my details, contacting me for verification and displaying my photo, age and public profile to eligible guests at my venue while checked in.</label>

 </section>
 <LiveNotice message={msg} clear={()=>M('')}/>
 <div className="pvActions">
 <button type="button" disabled={busy} onClick={()=>step?change(step-1):close()}>{step?'Back':'Cancel'}</button>
 <button className="pvNext" disabled={busy}>{busy?'Please wait…':step===3?'Submit for review':'Continue'}</button></div>
 {step===0&&p.status!=='new'&&<button type="button" disabled={busy} onClick={()=>{if(confirm('Delete your Live profile, private conversations and groups you created? Check-in ends. Core stays active. Reports, blocks and messages in other groups remain.'))task(async()=>{await send('/live/profile/delete');await refresh()})}}>Delete Live profile</button>}
 </form>
}
