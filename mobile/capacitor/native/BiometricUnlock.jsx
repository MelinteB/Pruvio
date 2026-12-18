import React,{useEffect,useRef,useState} from 'react';
import {Capacitor,registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
import {BiometricAuth,AndroidBiometryStrength} from '../../../mobile/capacitor/node_modules/@aparajita/capacitor-biometric-auth';
import {useApp,Panel} from './common';
import {request,send} from './api';
import {deviceFor,loginDevice,enrollDevice,disableDevice} from './device-login.mjs';
import {verifyBiometric} from './biometric-unlock.mjs';
const App=registerPlugin('App'),AndroidBiometrics=registerPlugin('PruvsBiometrics'),key=id=>'pruvs-biometric-lock:'+id;
const preference=id=>!!id&&localStorage.getItem(key(id))==='1';
export const fingerprintLogin=language=>loginDevice(AndroidBiometrics,send,request,language==='ro'?'Autentificare în Pruvs':'Sign in to Pruvs');
const setupError=(e,ro)=>e?.status===404?(ro?'Serviciul biometric nu este disponibil pe server.':'Fingerprint sign-in is unavailable on this server.'):e?.status?e.message:availabilityMessage(e?.code,ro);
const nativeBiometric=Capacitor.getPlatform()==='android'?{checkBiometry:()=>AndroidBiometrics.check(),authenticate:options=>AndroidBiometrics.authenticate(options)}:BiometricAuth;
const verify=(id,reason)=>verifyBiometric({native:Capacitor.isNativePlatform(),biometric:nativeBiometric,request,userId:id,strength:AndroidBiometryStrength.strong,reason});
const availabilityMessage=(code,ro)=>{
 switch(String(code)){
 case '11':return ro?'Înregistrează o amprentă în setările telefonului, apoi revino în Pruvs.':'Enroll a fingerprint in Android settings, then return to Pruvs.';
 case '12':return ro?'Telefonul nu oferă biometrie puternică aplicațiilor.':'This device does not offer strong biometrics to apps.';
 case '1':return ro?'Senzorul biometric este momentan indisponibil. Reîncearcă.':'The biometric sensor is temporarily unavailable. Try again.';
 case '15':return ro?'Este necesară actualizarea de securitate a telefonului.':'A device security update is required.';
 case 'activity_unavailable':case 'prompt_unavailable':return ro?'Fereastra biometrică nu a putut fi deschisă. Reîncearcă.':'The native biometric prompt could not be opened. Try again.';
 default:return ro?'Verificarea biometrică nu a reușit.':'Biometric verification did not complete. Check that a fingerprint is enrolled.';
 }
};
const eventName='pruvs:biometric-preference';
export function BiometricSettings(){
 const {user,language}=useApp(),id=user?.id,ro=language==='ro';
 const [enabled,setEnabled]=useState(()=>preference(id)),[busy,setBusy]=useState(false),[error,setError]=useState(''),[availability,setAvailability]=useState(null);
 useEffect(()=>{
  if(!Capacitor.isNativePlatform()||!id)return;
  let active=true,handle;
  const check=()=>nativeBiometric.checkBiometry().then(v=>{if(active)setAvailability(v)}).catch(()=>{if(active)setAvailability({strongBiometryIsAvailable:false,code:'prompt_unavailable'})});
  void check();
  App.addListener('appStateChange',event=>{if(event.isActive)void check()}).then(h=>{if(active)handle=h;else h.remove()}).catch(()=>{});
  return()=>{active=false;handle?.remove();};
 },[id]);
 if(!Capacitor.isNativePlatform()||!id)return null;
 async function change(){
  setBusy(true);setError('');
  try{
   if(enabled){
    await verify(id,ro?'Confirmă identitatea':'Confirm your identity');
    await disableDevice(id,AndroidBiometrics,send);
   }else await enrollDevice(id,AndroidBiometrics,send,ro?'Activează autentificarea':'Enable fingerprint sign-in');
   setEnabled(!enabled);window.dispatchEvent(new Event(eventName));
  }catch(e){setError(setupError(e,ro));}finally{setBusy(false);}
 }
 return <Panel title={ro?'Deblocare biometrică':'Biometric unlock'}><p>{ro?'Folosește amprenta și după deconectare. Dezactivează pentru a elimina cheia dispozitivului.':'Use your fingerprint to unlock Pruvs and sign in again after signing out. Disable here to remove this device key.'}</p>{availability?.strongBiometryIsAvailable===false&&<p role="status">{availabilityMessage(availability.code,ro)}</p>}{error&&<p role="alert">{error}</p>}<button type="button" disabled={busy} onClick={change}>{enabled?(ro?'Dezactivează':'Disable'):(ro?'Activează':'Enable')}</button></Panel>;
}
export function BiometricGate({children}){
 const {user,language,logout}=useApp(),id=user?.id,ro=language==='ro';
 const [fresh]=useState(()=>!!id&&sessionStorage.getItem('pruvs-enroll-user')===String(id));
 const [locked,setLocked]=useState(()=>!fresh&&Capacitor.isNativePlatform()&&preference(id)),[busy,setBusy]=useState(false),[error,setError]=useState(''),[foreground,setForeground]=useState(false);
 const [setup,setSetup]=useState(()=>fresh&&Capacitor.getPlatform()==='android'&&!deviceFor(id));
 useEffect(()=>{
  if(id)sessionStorage.removeItem('pruvs-enroll-user');
 },[id]);
 // A cold locked launch must not mount protected routes until verified.
 // After first unlock, keep the same DOM subtree and file inputs across pauses.
 const [mounted,setMounted]=useState(()=>!locked);
 const [covered,setCovered]=useState(false);
 const prompting=useRef(false), autoPrompted=useRef(false);
 useEffect(()=>{
  if(!id||!Capacitor.isNativePlatform())return;
  let active=true,handle,revision=0;
  const android=Capacitor.getPlatform()==='android';
  const pref=()=>{if(!preference(id)){setLocked(false);setMounted(true);setCovered(false);}};
  async function transition(event){
   if(!active)return;
   const ticket=++revision;
   if(!event.isActive){
    setForeground(false);
    if(preference(id)){
     setCovered(true);
     if(!android&&!prompting.current)setLocked(true);
    }
    return;
   }
   if(android){
    // Android dispatches the activity result before its resume notification.
    // On bridge failure, require unlock instead of showing the protected view.
    let mustLock=true;
    try{mustLock=(await AndroidBiometrics.resumeState())?.lock!==false;}catch{}
    if(!active)return;
    if(mustLock&&preference(id))setLocked(true);
   }
   if(!active||ticket!==revision)return;
   setCovered(false);
   setForeground(true);
  }
  App.addListener('appStateChange',transition).then(h=>{if(active)handle=h;else h.remove()}).catch(()=>{});
  App.getState().then(e=>{if(active&&revision===0)void transition(e)}).catch(()=>{});
  window.addEventListener(eventName,pref);
  return()=>{active=false;handle?.remove();window.removeEventListener(eventName,pref);};
 },[id]);
 async function unlock(){
  if(prompting.current)return;
  prompting.current=true;setBusy(true);setError('');
  try{await verify(id,ro?'Deblochează Pruvs':'Unlock Pruvs');setMounted(true);setLocked(false);}
  catch{setError(ro?'Deblocarea nu a reușit. Reîncearcă sau autentifică-te din nou.':'Unlock failed. Try again or sign in again.');}
  finally{prompting.current=false;setBusy(false);}
 }
 React.useEffect(()=>{
  if(!locked){autoPrompted.current=false;return;}
  if(id&&foreground&&!autoPrompted.current){autoPrompted.current=true;void unlock();}
 },[locked,id,foreground]);
 async function enroll(){
  if(prompting.current)return;
  prompting.current=true;setBusy(true);setError('');
  try{
   await enrollDevice(id,AndroidBiometrics,send,ro?'Activează autentificarea':'Enable fingerprint sign-in');
   setSetup(false);
  }catch(e){setError(setupError(e,ro));}
  finally{prompting.current=false;setBusy(false);}
 }
 if(setup)return <main className="app core-experience boot" style={{padding:24,display:'grid',placeContent:'center',minHeight:'100dvh'}}>
  <Panel title={ro?'Deblocare biometrică':'Biometric unlock'}>
   <p>{ro?'Folosești amprenta data viitoare, chiar și după deconectare?':'Use your fingerprint next time, even after signing out?'}</p>
   {error&&<p role="alert">{error}</p>}
   <button className="primary full" type="button" disabled={busy} onClick={enroll}>{ro?'Activează':'Enable fingerprint'}</button>
   <button type="button" disabled={busy} onClick={()=>setSetup(false)}>{ro?'Mai târziu':'Not now'}</button>
  </Panel></main>;
 if(!id)return children;
 const hidden=locked||covered;
 return <>
  {mounted&&<div data-pruvs-protected="" hidden={hidden} inert={hidden} aria-hidden={hidden||undefined}
    style={{display:hidden?'none':'contents'}}>{children}</div>}
  {locked&&<main className="app core-experience boot" style={{padding:24,display:'grid',placeContent:'center',minHeight:'100dvh'}}><Panel title="Pruvs"><p>{ro?'Aplicație blocată':'App locked'}</p>{error&&<p role="alert">{error}</p>}<button className="primary full" type="button" disabled={busy} onClick={unlock}>{ro?'Deblochează biometric':'Unlock with biometrics'}</button><button type="button" disabled={busy} onClick={async()=>{try{await logout()}catch{setError(ro?'Deconectarea nu a reușit.':'Could not sign out.')}}}>{ro?'Autentifică-te din nou':'Sign in again'}</button></Panel></main>}
 </>;
}
