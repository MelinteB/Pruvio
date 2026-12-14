import React,{useEffect,useRef,useState} from 'react';
import {MessageCircle,X,ArrowRight} from 'lucide-react';
import {useLocation,useNavigate} from 'react-router-dom';
import {request,send} from '../api';
import {t} from '../i18n';
import './project-chat-alert.css';

export function ChatAlert({alert,onOpen,onClose}){
 return <aside className="project-chat-toast" role="status" aria-label={t('New project message')}>
  <div className="project-chat-toast-head"><button type="button" className="project-chat-toast-preview" onClick={onOpen}><span className="project-chat-toast-icon"><MessageCircle size={23}/></span><span className="project-chat-toast-copy"><strong>{alert.title}</strong><span>{alert.body}</span></span></button><button type="button" className="project-chat-toast-close" aria-label={t('Close notification')} onClick={onClose}><X size={20}/></button></div>
  <button type="button" className="project-chat-toast-open" onClick={onOpen}>{t('Open project chat')} <ArrowRight size={17}/></button>
 </aside>;
}
export default function ProjectChatAlerts({userId}){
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
   try{const response=await request('/inbox/chat-alerts');if(active)setAlerts(response.alerts||[]);}
   catch{}finally{inFlight=false;}
  }
  load();
  const interval=window.setInterval(load,5000);
  window.addEventListener('focus',load);document.addEventListener('visibilitychange',load);
  return()=>{active=false;window.clearInterval(interval);window.removeEventListener('focus',load);document.removeEventListener('visibilitychange',load);};
 },[userId,location.pathname,location.search]);
 const currentUrl=location.pathname+'?view='+new URLSearchParams(location.search).get('view');
 const alert=alerts.find(x=>!dismissed.has(x.id)&&x.url!==currentUrl);
 // Do not interrupt a conversation the user already has open.
 useEffect(()=>{
  const visible=alerts.filter(x=>x.url===currentUrl&&!dismissed.has(x.id));
  if(!visible.length)return;
  setDismissed(previous=>new Set([...previous,...visible.map(x=>x.id)]));
  for(const item of visible)send('/inbox/'+encodeURIComponent(item.id)+'/read',{read:true}).catch(()=>{});
 },[alerts,currentUrl,dismissed]);
 if(!alert)return null;
 function close(){setDismissed(previous=>new Set([...previous,alert.id]));}
 function open(){
  close();
  if(!/^\/projects\/[1-9][0-9]{0,11}\?view=chat$/.test(alert.url))return;
  send('/inbox/'+encodeURIComponent(alert.id)+'/read',{read:true}).catch(()=>{});
  if(account.current===userId)navigate(alert.url);
 }
 return <ChatAlert alert={alert} onClose={close} onOpen={open}/>;
}
