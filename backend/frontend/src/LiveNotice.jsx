import React,{useEffect,useRef} from 'react'
import {createPortal} from 'react-dom'
import {CircleAlert,CheckCircle2} from 'lucide-react'

export function explain(error){
 if(error.status===429)return 'Too many attempts. Wait a few minutes before trying again.'
 if(error.status===401)return 'Your session expired. Sign in again to continue.'
 if(error.status>=500)return 'We could not reach the service. Try again shortly.'
 if(error.name==='EncodingError')return 'We could not read this photo. Try a different JPG or PNG.'
 if(error.name==='TypeError')return 'Check your connection and try again.'
 if(error.message==='Move closer or improve GPS accuracy.')return 'You’re outside the venue radius. Move closer and turn on precise location.'
 return typeof error.detail==='string'?error.detail:error.message||'Try again in a moment.'
}
export default function LiveNotice({message,clear}){
 const ref=useRef()
 useEffect(()=>{
   if(!message)return
   const dialog=ref.current
   dialog.showModal()
   return()=>dialog.close()
 },[message])
 if(!message)return null
 const ok=message==='Sent for review.'||message==='Code copied.'
 return createPortal(<dialog className="liveNotice" ref={ref} aria-labelledby="pv-notice-title" aria-describedby="pv-notice-text" onCancel={clear}>
 {ok?<CheckCircle2/>:<CircleAlert/>}
 <h2 id="pv-notice-title">{ok?'Done':'Let’s fix that'}</h2><p id="pv-notice-text">{message}</p>
 <button type="button" onClick={clear}>Got it</button></dialog>,document.body)
}
