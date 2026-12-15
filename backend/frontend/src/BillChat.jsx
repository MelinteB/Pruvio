import React,{useEffect,useRef,useState} from 'react';
import {Send,MessageCircle} from 'lucide-react';
import {request,send} from './api';
import {t,getLanguage} from './i18n';
import {Panel,Message} from './common';
import './bill-chat.css';

export default function BillChat({token,userId}){
 const path='/bills/'+encodeURIComponent(token)+'/chat';
 const [messages,setMessages]=useState([]),[draft,setDraft]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true);
 const list=useRef(null),active=useRef(false),flight=useRef(false),lastId=useRef(null),nearBottom=useRef(true);
 async function load(){
   if(!active.current||flight.current||document.hidden)return;
   flight.current=true;
   try{const response=await request(path);if(active.current){setMessages(response.messages||[]);setError('');}}
   catch(e){if(active.current){if(e.status===404||e.status===403)setMessages([]);setError(e.message);}}
   finally{flight.current=false;if(active.current)setLoading(false)}
 }
 useEffect(()=>{
   active.current=true;load();
   const timer=setInterval(load,5000);
   window.addEventListener('focus',load);document.addEventListener('visibilitychange',load);
   return()=>{active.current=false;clearInterval(timer);window.removeEventListener('focus',load);document.removeEventListener('visibilitychange',load)};
 },[path]);
 useEffect(()=>{
   const id=messages.at(-1)?.id;
   if(id!==lastId.current&&nearBottom.current&&list.current)list.current.scrollTop=list.current.scrollHeight;
   lastId.current=id;
 },[messages]);
 async function submit(event){
   event.preventDefault();if(busy||!draft.trim())return;
   setBusy(true);setError('');
   try{await send(path,{text:draft.trim()});if(active.current){setDraft('');nearBottom.current=true;await load();}}
   catch(e){if(active.current)setError(e.message)}
   finally{if(active.current)setBusy(false)}
 }
 return <Panel className="bill-chat-panel">
   <header className="bill-chat-heading"><MessageCircle size={23}/><div><h2>{t('Bill chat')}</h2><small>{t('Joined participants only')}</small></div></header>
   {error&&<Message error={error}/>}
   <div ref={list} className="bill-chat-log" role="log" aria-label={t('Bill messages')} aria-live="polite" onScroll={e=>{const el=e.currentTarget;nearBottom.current=el.scrollHeight-el.scrollTop-el.clientHeight<48}}>
     {messages.map(m=><div key={m.id} className={'bill-chat-bubble'+(m.user_id===userId?' own':'')}><strong>{m.sender}</strong><p>{m.text}</p><small>{new Date(m.created_at).toLocaleString(getLanguage()==='ro'?'ro-RO':'en-GB')}</small></div>)}
     {!messages.length&&<p className="muted">{t(loading?'Loading…':'No messages yet. Say hello to your group.')}</p>}
   </div>
   <form className="bill-chat-compose" onSubmit={submit}><input maxLength={1200} aria-label={t('Message to bill participants')} placeholder={t('Write a message…')} value={draft} onChange={e=>setDraft(e.target.value)}/><button className="primary" type="submit" disabled={busy||!draft.trim()} aria-label={t('Send message')}><Send size={18}/><span>{t('Send')}</span></button></form>
 </Panel>
}
