import React,{useEffect,useRef,useState} from 'react';
import {MessageCircle,Wallet,X,ArrowRight} from 'lucide-react';
import {useLocation,useNavigate} from 'react-router-dom';
import {request,send} from '../api';
import {t} from '../i18n';
import './project-chat-alert.css';

export function isAlertDestination(alert){
 if(alert.kind==='live_chat')return alert.url==='/live?tab=chats';
 if(alert.kind==='bill_chat')return /^\/bill\/[A-Za-z0-9_-]{4,128}\?view=chat$/.test(alert.url);
 if(alert.kind==='reminder')return /^\/bill\/[A-Za-z0-9_-]{4,128}\?view=people&payment=1$/.test(alert.url);
 if(alert.kind==='project_reminder')return /^\/projects\/[1-9][0-9]{0,11}\?view=settlement$/.test(alert.url);
 return /^\/projects\/[1-9][0-9]{0,11}\?view=chat$/.test(alert.url);
}

export function ChatAlert({alert,onOpen,onClose}){
 const reminder=['reminder','project_reminder'].includes(alert.kind);
 const Icon=reminder?Wallet:MessageCircle;
 return <aside className="project-chat-toast" role="status" aria-label={t(reminder?'Payment reminder':alert.kind==='live_chat'?'New Live message':alert.kind==='bill_chat'?'New bill message':'New project message')}>
  <div className="project-chat-toast-head"><button type="button" className="project-chat-toast-preview" onClick={onOpen}><span className="project-chat-toast-icon"><Icon size={23}/></span><span className="project-chat-toast-copy"><strong>{alert.title}</strong><span>{alert.body}</span></span></button><button type="button" className="project-chat-toast-close" aria-label={t('Close notification')} onClick={onClose}><X size={20}/></button></div>
  <button type="button" className="project-chat-toast-open" onClick={onOpen}>{t(reminder?'Open payment options':alert.kind==='live_chat'?'Open Live chats':alert.kind==='bill_chat'?'Open bill chat':'Open project chat')} <ArrowRight size={17}/></button>
 </aside>;
}
export default function ProjectChatAlerts({userId,projectsEnabled=true}){
 const location=useLocation(),navigate=useNavigate();
 const [alerts,setAlerts]=useState([]),[dismissed,setDismissed]=useState(()=>{try{return new Set(JSON.parse(sessionStorage.getItem('pruvs-chat-dismissed:'+userId)||'[]'));}catch{return new Set();}});
 const account=useRef(userId);account.current=userId;
 useEffect(()=>{try{sessionStorage.setItem('pruvs-chat-dismissed:'+userId,JSON.stringify([...dismissed].slice(-200)));}catch{}},[userId,dismissed]);
 useEffect(()=>{
  if(!userId)return;
  let active=true,inFlight=false;
  async function load(){
   if(inFlight||document.hidden)return;
   inFlight=true;
   try{const response=await request('/inbox/live-alerts');if(active)setAlerts((response.alerts||[]).filter(item=>projectsEnabled||['reminder','bill_chat','live_chat'].includes(item.kind)));}
   catch{}finally{inFlight=false;}
  }
  load();
  const interval=window.setInterval(load,5000);
  window.addEventListener('focus',load);document.addEventListener('visibilitychange',load);
  return()=>{active=false;window.clearInterval(interval);window.removeEventListener('focus',load);document.removeEventListener('visibilitychange',load);};
 },[userId,location.pathname,location.search,projectsEnabled]);
 const currentUrl=location.pathname==='/live'?'/live?tab=chats':location.pathname+'?view='+new URLSearchParams(location.search).get('view');
 const alert=alerts.find(x=>!dismissed.has(x.id)&&(!['project_chat','bill_chat','live_chat'].includes(x.kind)||x.url!==currentUrl));
 // Do not interrupt a conversation the user already has open.
 useEffect(()=>{
  const visible=alerts.filter(x=>['project_chat','bill_chat','live_chat'].includes(x.kind)&&x.url===currentUrl&&!dismissed.has(x.id));
  if(!visible.length)return;
  setDismissed(previous=>new Set([...previous,...visible.map(x=>x.id)]));
  for(const item of visible)send('/inbox/'+encodeURIComponent(item.id)+'/read',{read:true}).catch(()=>{});
 },[alerts,currentUrl,dismissed]);
 if(!alert)return null;
 function close(){setDismissed(previous=>new Set([...previous,alert.id]));}
 function open(){
  close();
  if(!isAlertDestination(alert))return;
  send('/inbox/'+encodeURIComponent(alert.id)+'/read',{read:true}).catch(()=>{});
  if(account.current===userId)navigate(alert.url);
 }
 return <ChatAlert alert={alert} onClose={close} onOpen={open}/>;
}
