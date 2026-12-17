import React,{useEffect,useRef,useState} from 'react';
import {Capacitor,registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
import {BiometricAuth,AndroidBiometryStrength} from '../../../mobile/capacitor/node_modules/@aparajita/capacitor-biometric-auth';
import {useApp,Panel} from './common';
import {request} from './api';
import {verifyBiometric} from './biometric-unlock.mjs';
const App=registerPlugin('App'),key=id=>'pruvs-biometric-lock:'+id;
const preference=id=>!!id&&localStorage.getItem(key(id))==='1';
export function clearBiometricPreference(id){if(id)localStorage.removeItem(key(id));}
const verify=(id,reason)=>verifyBiometric({native:Capacitor.isNativePlatform(),biometric:BiometricAuth,request,userId:id,strength:AndroidBiometryStrength.strong,reason});
const eventName='pruvs:biometric-preference';
export function BiometricSettings(){
 const {user,language}=useApp(),id=user?.id,ro=language==='ro';
 const [enabled,setEnabled]=useState(()=>preference(id)),[busy,setBusy]=useState(false),[error,setError]=useState('');
 if(!Capacitor.isNativePlatform()||!id)return null;
 async function change(){
  setBusy(true);setError('');
  try{
   await verify(id,ro?'Confirmă identitatea':'Confirm your identity');
   if(enabled)clearBiometricPreference(id);else localStorage.setItem(key(id),'1');
   setEnabled(!enabled);window.dispatchEvent(new Event(eventName));
  }catch{setError(ro?'Verificarea biometrică nu a reușit.':'Biometric verification did not complete.');}finally{setBusy(false);}
 }
 return <Panel title={ro?'Deblocare biometrică':'Biometric unlock'}><p>{ro?'Deblochează sesiunea activă cu amprenta sau Face ID, fără cheie de acces.':'Unlock your existing session with your device fingerprint or Face ID. No passkey or browser is needed.'}</p>{error&&<p role="alert">{error}</p>}<button type="button" disabled={busy} onClick={change}>{enabled?(ro?'Dezactivează':'Disable'):(ro?'Activează':'Enable')}</button></Panel>;
}
export function BiometricGate({children}){
 const {user,language,logout}=useApp(),id=user?.id,ro=language==='ro';
 const [locked,setLocked]=useState(()=>Capacitor.isNativePlatform()&&preference(id)),[busy,setBusy]=useState(false),[error,setError]=useState(''),[foreground,setForeground]=useState(false);
 const prompting=useRef(false), autoPrompted=useRef(false);
 useEffect(()=>{
  if(!id||!Capacitor.isNativePlatform())return;
  let active=true,handle;
  const lock=()=>{if(preference(id)&&!prompting.current)setLocked(true);};
  const pref=()=>{if(!preference(id))setLocked(false);};
  App.getState().then(e=>{if(active)setForeground(e.isActive===true)}).catch(()=>{});
  App.addListener('appStateChange',e=>{if(active){setForeground(e.isActive===true);if(!e.isActive)lock();}}).then(h=>{if(active)handle=h;else h.remove()}).catch(()=>{});
  window.addEventListener(eventName,pref);
  return()=>{active=false;handle?.remove();window.removeEventListener(eventName,pref);};
 },[id]);
 async function unlock(){
  if(prompting.current)return;
  prompting.current=true;setBusy(true);setError('');
  try{await verify(id,ro?'Deblochează Pruvs':'Unlock Pruvs');setLocked(false);}
  catch{setError(ro?'Deblocarea nu a reușit. Reîncearcă sau autentifică-te din nou.':'Unlock failed. Try again or sign in again.');}
  finally{prompting.current=false;setBusy(false);}
 }
 React.useEffect(()=>{
  if(!locked){autoPrompted.current=false;return;}
  if(id&&foreground&&!autoPrompted.current){autoPrompted.current=true;void unlock();}
 },[locked,id,foreground]);
 if(!locked||!id)return children;
 return <main className="app core-experience boot" style={{padding:24,display:'grid',placeContent:'center',minHeight:'100dvh'}}><Panel title="Pruvs"><p>{ro?'Aplicație blocată':'App locked'}</p>{error&&<p role="alert">{error}</p>}<button className="primary full" type="button" disabled={busy} onClick={unlock}>{ro?'Deblochează biometric':'Unlock with biometrics'}</button><button type="button" disabled={busy} onClick={async()=>{try{await logout()}catch{setError(ro?'Deconectarea nu a reușit.':'Could not sign out.')}}}>{ro?'Autentifică-te din nou':'Sign in again'}</button></Panel></main>;
}
