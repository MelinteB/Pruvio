import React,{useEffect,useRef,useState} from 'react';
import {FolderKanban,CheckCircle2,X,Users,LockKeyhole} from 'lucide-react';
import {useLocation,useNavigate} from 'react-router-dom';
import {request,send} from '../api';
import {t} from '../i18n';
import './project-join-prompt.css';

export function ProjectJoinDialog({name,busy=false,error='',onJoin,onDecline,onLater,linkOnly=false}){
 const ref=useRef(null),later=useRef(null);
 useEffect(()=>{
  const dialog=ref.current,previous=document.activeElement;
  if(!dialog)return;
  if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');
  later.current?.focus();
  return()=>{if(dialog.open&&typeof dialog.close==='function')dialog.close();previous?.focus?.();};
 },[]);
 return <dialog ref={ref} className="project-join-dialog" aria-labelledby="project-join-title" aria-describedby="project-join-description" onCancel={event=>{event.preventDefault();if(!busy)onLater();}}>
  <div className="project-join-content"><button type="button" className="project-join-x" aria-label={t('Not now')} onClick={onLater} disabled={busy}><X size={20}/></button>
  <span className="project-join-symbol"><FolderKanban size={30}/><span><Users size={15}/></span></span>
  <span className="project-join-eyebrow">{t('Project invitation')}</span>
  <h2 id="project-join-title">{t('Join this project?')}</h2><strong className="project-join-name">{name}</strong>
  <p id="project-join-description">{t('Join to view shared expenses, participant balances and project chat.')}</p>
  <p className="project-join-privacy"><LockKeyhole size={15}/>{t('Your payment details remain private unless you choose to share them.')}</p>
  {error&&<p role="alert" className="project-join-error">{t(error)}</p>}
  <button type="button" className="primary full project-join-confirm" disabled={busy} onClick={onJoin}><CheckCircle2 size={20}/>{t(busy?'Saving…':'Accept and join')}</button>
  <div className="project-join-secondary"><button type="button" ref={later} className="secondary" disabled={busy} onClick={onLater}>{t('Not now')}</button>{!linkOnly&&<button type="button" className="secondary" disabled={busy} onClick={onDecline}>{t('Decline')}</button>}</div>
  </div>
 </dialog>;
}

export default function ProjectInvitationPrompt({userId}){
 const location=useLocation(),navigate=useNavigate();
 const [invitations,setInvitations]=useState([]),[deferred,setDeferred]=useState([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const account=useRef(userId),running=useRef(false);
 useEffect(()=>{account.current=userId;setInvitations([]);setDeferred([]);setError('');setBusy(false);running.current=false;},[userId]);
 useEffect(()=>{
  if(!userId)return;
  let active=true,inFlight=false;
  async function load(){
   if(inFlight||running.current||document.hidden)return;
   inFlight=true;
   try{const response=await request('/bill-projects');if(active&&!running.current)setInvitations((response.projects||[]).filter(p=>p.membership_status==='invited'));}
   catch{}finally{inFlight=false;}
  }
  load();
  const interval=window.setInterval(load,8000);
  window.addEventListener('focus',load);document.addEventListener('visibilitychange',load);
  return()=>{active=false;window.clearInterval(interval);window.removeEventListener('focus',load);document.removeEventListener('visibilitychange',load);};
 },[userId,location.pathname]);
 const invitation=invitations.find(x=>!deferred.includes(x.id));
 if(!userId||!invitation||location.pathname.startsWith('/projects/join/'))return null;
 function later(){setDeferred(prev=>[...prev,invitation.id]);setError('');}
 async function respond(action){
  if(running.current)return;
  running.current=true;setBusy(true);setError('');
  const uid=userId,id=invitation.id;
  try{
   await send('/bill-projects/'+encodeURIComponent(id)+'/'+action,{});
   if(account.current!==uid)return;
   setInvitations(prev=>prev.filter(x=>x.id!==id));setDeferred(prev=>[...prev,id]);
   window.dispatchEvent(new Event('pruvs-project-invitations-changed'));
   if(location.pathname==='/projects/'+id&&action==='decline')navigate('/projects',{replace:true});
  }catch(e){if(account.current===uid)setError(e.message||'Unable to update project invitation.');}
  finally{if(account.current===uid){running.current=false;setBusy(false);}}
 }
 return <ProjectJoinDialog key={invitation.id} name={invitation.name} busy={busy} error={error} onJoin={()=>respond('accept')} onDecline={()=>respond('decline')} onLater={later}/>;
}
