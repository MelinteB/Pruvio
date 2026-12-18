import React,{useEffect,useRef,useState} from 'react';
import {useNavigate,useLocation} from 'react-router-dom';
import {registerPlugin,Capacitor} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
import {request,send} from './api';
import {useApp,Panel,Message,Check} from './common';
import {notificationRoute,localId,notificationTap,resolveNotificationTap} from './notification-route.mjs';
const Push=registerPlugin('PushNotifications'),Local=registerPlugin('LocalNotifications'),App=registerPlugin('App');
const platform=Capacitor.getPlatform();
const configured=import.meta.env.VITE_PRUVS_NATIVE_PUSH_CLIENT==='true';
const key='pruvs-native-notifications';
const currentDevice=()=>{try{return JSON.parse(localStorage.getItem(key)||'null')}catch{return null}};
function store(value){if(value)localStorage.setItem(key,JSON.stringify(value));else localStorage.removeItem(key);}
let registering=null,sessionEpoch=0;
async function registerDevice(userId){
 if(registering)return registering;
 const epoch=sessionEpoch;
 registering=(async()=>{
  let sub,error,timer;
  try{
   let permission=await Push.checkPermissions();
   if(permission.receive!=='granted')permission=await Push.requestPermissions();
   if(permission.receive!=='granted')throw Error('Notification permission not granted.');
   if(platform==='android'){
     await Push.createChannel({id:'pruvs_updates',name:'Pruvs updates',description:'Receipts, split bills and reminders',importance:4,visibility:0,vibration:true});
   }
   const tokenPromise=new Promise((resolve,reject)=>{
    timer=setTimeout(()=>reject(Error('Device registration timed out.')),20000);
    Promise.all([Push.addListener('registration',e=>resolve(e.value)),Push.addListener('registrationError',()=>reject(Error('Device registration failed.')))]).then(async handles=>{
      [sub,error]=handles;
      try{await Push.register()}catch(e){reject(e)}
    },reject);
   });
   const token=await tokenPromise;
   if(epoch!==sessionEpoch)throw Error('Account changed. Enable notifications again.');
   const {id:app_id}=await App.getInfo();
   const result=await send('/notifications-api/native-subscribe',{platform,token,app_id});
   if(epoch!==sessionEpoch)throw Error('Account changed.');
   store({userId,deviceId:result.device_id});
   return result.device_id;
  }finally{clearTimeout(timer);await Promise.allSettled([sub?.remove(),error?.remove()]);}
 })().finally(()=>{registering=null});
 return registering;
}
export async function clearNativeNotifications(){
 sessionEpoch++;store(null);
 if(configured)await Promise.allSettled([Push.removeAllDeliveredNotifications(),Local.removeAllDeliveredNotifications(),Push.unregister()]);
}
export function NativeNotificationBridge(){
 const {user}=useApp(),nav=useNavigate();
 const uid=useRef(user?.id),pending=useRef(null),navigate=useRef(nav);uid.current=user?.id;navigate.current=nav;
 const drain=()=>{const result=resolveNotificationTap(pending.current,uid.current);pending.current=result.pending;if(result.target)navigate.current(result.target);};
 useEffect(()=>{drain()},[user?.id]);
 useEffect(()=>{
  if(!configured)return;
  let active=true;const handles=[];
  const attach=async(type,plugin,fn)=>{const h=await plugin.addListener(type,fn);if(active)handles.push(h);else await h.remove()};
  const open=raw=>{if(!active)return;const tap=notificationTap(raw,currentDevice());if(tap){pending.current=tap;drain();}};
  attach('pushNotificationActionPerformed',Push,event=>open(event.notification?.data?.url)).catch(()=>{});
  attach('localNotificationActionPerformed',Local,event=>open(event.notification?.extra?.url)).catch(()=>{});
  attach('pushNotificationReceived',Push,async event=>{
   window.dispatchEvent(new Event('pruvs:inbox-updated'));
   const record=currentDevice(),target=notificationRoute(event.data?.url);
   if(platform!=='android'||!uid.current||record?.userId!==uid.current||!target)return;
   // Android foreground messages are not displayed by FCM automatically.
   await Local.schedule({notifications:[{id:localId(event.data?.event_id||event.id),title:event.title||'Pruvs',body:event.body||'',channelId:'pruvs_updates',smallIcon:'ic_pruvs_notification',iconColor:'#3979E8',extra:{url:target}}]}).catch(()=>{});
  }).catch(()=>{});
  return()=>{active=false;handles.forEach(h=>h.remove())};
 },[]);
 return null;
}
export default function NativeNotifications({embedded=false}){
 const {user,language,refresh}=useApp(),location=useLocation(),nav=useNavigate(),ro=language==='ro';
 const T=(en,romanian)=>ro?romanian:en;
 const [state,setState]=useState(null),[prefs,setPrefs]=useState({}),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [device,setDevice]=useState(()=>{const saved=currentDevice();return saved&&saved.userId===user?.id?saved.deviceId:'';});
 const available=configured&&state?.native_enabled?.[platform]===true&&state?.worker_enabled!==false;
 const readiness=!configured?platform==='ios'?T('APNs is not configured for this build.','APNs nu este configurat pentru această versiune.'):T('This Android build does not include Firebase configuration. Install the latest APK.','Această versiune Android nu include configurarea Firebase. Instalează ultimul APK.'):!state?T('Checking native notification service…','Se verifică serviciul de notificări…'):!state.native_enabled?T('The backend native notification API is not deployed yet.','API-ul de notificări native nu este instalat încă.') :state.native_enabled[platform]!==true?T('Native push is disabled on this server. Check the push configuration in Render.','Notificările native sunt dezactivate pe server. Verifică configurarea push în Render.'):state.worker_enabled===false?T('The notification worker is not running.','Procesul de trimitere a notificărilor nu rulează.'):null;
 const current=Array.isArray(state?.devices)?state.devices.find(d=>d&&d.id===device&&d.transport===platform&&d.active&&d.current_login):undefined;
 async function load(){const s=await request('/notifications-api/state?transport='+platform);setState(s);setPrefs(s.preferences||{});return s}
 async function run(fn){setBusy(true);setError('');try{await fn()}catch(e){setError(e.message)}finally{setBusy(false)}}
 useEffect(()=>{
  if(!user?.id)return;
  let active=true,handle;
  const refreshState=()=>{if(active)void run(load)};
  refreshState();
  window.addEventListener('online',refreshState);
  App.addListener('appStateChange',event=>{if(event.isActive)refreshState()}).then(h=>{if(active)handle=h;else h.remove()}).catch(()=>{});
  return()=>{active=false;window.removeEventListener('online',refreshState);handle?.remove();};
 },[user?.id]);
 useEffect(()=>{
  const code=new URLSearchParams(location.hash.slice(1)).get('confirm');
  if(!code||!notificationRoute('/notifications#confirm='+code))return;
  if(!user?.id)return;
  run(async()=>{const r=await send('/notifications-api/confirm',{code});store({userId:user.id,deviceId:r.device_id});setDevice(r.device_id);nav('/account#preferences',{replace:true});});
 },[location.hash,user?.id]);
 const labels={push_enabled:T('Device notifications','Notificări pe dispozitiv'),email_enabled:T('Email notifications','Notificări prin email'),receipts:T('Receipts','Bonuri'),bills:T('Split bill activity','Activitate note de plată'),reminders:T('Payment reminders','Mementouri de plată')};
 return <><Panel title={T('Pruvs '+platform+' notifications','Notificări Pruvs '+platform)}>
  {error&&<Message error={error}/>} {notice&&<Message>{notice}</Message>}
  <p>{!available?readiness:current?.confirmed_at?T('This device is ready.','Dispozitivul este pregătit.'):T('Enable notifications and tap the test message to confirm delivery.','Activează notificările și atinge mesajul de test pentru confirmare.')}</p>
  <div className="row wrap"><button className="primary" disabled={!available||busy} onClick={()=>run(async()=>{const id=await registerDevice(user.id);setDevice(id);await send('/notifications-api/test',{device_id:id});await load();await refresh();setNotice(T('Test queued. Tap the Pruvs notification when it arrives.','Test trimis. Atinge notificarea Pruvs când sosește.'))})}>{T('Enable on this device','Activează pe acest dispozitiv')}</button>
  <button disabled={!current||busy||!available} onClick={()=>run(async()=>{await send('/notifications-api/test',{device_id:device});setNotice(T('Test queued.','Test trimis.'));await load()})}>{T('Send test notification','Trimite notificare de test')}</button>
  <button disabled={busy} onClick={()=>run(load)}>{T('Refresh','Actualizează')}</button>
  {current&&<button disabled={busy} onClick={()=>run(async()=>{await send('/notifications-api/disable',{device_id:device});await clearNativeNotifications();setDevice('');await load()})}>{T('Disable this device','Dezactivează dispozitivul')}</button>}</div>
  <small>{T('Manage banners and lock-screen message previews in your phone notification settings.','Gestionează bannerele și previzualizarea mesajelor în setările telefonului.')}</small></Panel>
  <Panel title={T('Account-wide notification preferences','Preferințe notificări pentru cont')}>{Object.entries(prefs).map(([k,v])=><Check key={k} label={labels[k]||k} checked={v} onChange={e=>setPrefs({...prefs,[k]:e.target.checked})}/>)}<button disabled={busy||!state} onClick={()=>run(async()=>{await send('/notifications-api/preferences',prefs,'PUT');setNotice(T('Preferences saved.','Preferințe salvate.'))})}>{T('Save preferences','Salvează preferințele')}</button></Panel></>;
}
