import React,{useEffect,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {ArrowRight,Link2,ScanLine,X} from 'lucide-react';
import {t} from '../i18n';
import {Message} from '../common';
import './join-invitation.css';

export function invitationToken(value,origin=window.location.origin){
  let url;
  try {url=new URL(String(value||'').trim(),origin);} catch {throw new Error('Enter a valid Pruvs invitation link.');}
  if(url.origin!==origin||url.username||url.password)throw new Error('Please use a link for this Pruvs website.');
  const match=url.pathname.match(/^\/(?:join|bill)\/([A-Za-z0-9_-]+)\/?$/);
  if(!match)throw new Error('Paste the complete Pruvs invitation link.');
  return match[1];
}
function releaseCamera(stream){stream?.getTracks?.().forEach(track=>track.stop());}

export default function JoinInvitation(){
 const navigate=useNavigate();
 const [value,setValue]=useState(''),[error,setError]=useState(''),[cameraError,setCameraError]=useState(''),[scanning,setScanning]=useState(false),[ready,setReady]=useState(false),[manual,setManual]=useState(false);
 const video=useRef(null),generation=useRef(0),streamRef=useRef(null),timer=useRef(null),lastInvalid=useRef('');
 function stopCamera(){
  generation.current++;
  if(timer.current!=null){window.clearTimeout(timer.current);timer.current=null;}
  releaseCamera(streamRef.current);streamRef.current=null;
  if(video.current)video.current.srcObject=null;
 }
 useEffect(()=>()=>stopCamera(),[]);
 useEffect(()=>{
  if(!scanning)return;
  const onHide=()=>{if(document.hidden){stopCamera();setScanning(false);setReady(false);}};
  document.addEventListener('visibilitychange',onHide);
  return()=>document.removeEventListener('visibilitychange',onHide);
 },[scanning]);
 function cancel(){stopCamera();setScanning(false);setReady(false);}
 function openInvitation(raw){
  const token=invitationToken(raw);
  cancel();navigate('/join/'+encodeURIComponent(token));
 }
 function submit(event){
  event.preventDefault();
  try{openInvitation(value);}catch(e){setError(t(e.message));}
 }
 async function startCamera(){
  if(scanning)return;
  setCameraError('');setError('');setReady(false);setScanning(true);lastInvalid.current='';
  const run=++generation.current;
  let stream;
  try{
   if(!navigator.mediaDevices?.getUserMedia)throw new Error('camera-unavailable');
   stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
   if(run!==generation.current){releaseCamera(stream);return;}
   streamRef.current=stream;
   const decoder=(await import('jsqr')).default;
   if(run!==generation.current)return;
   const el=video.current;if(!el)throw new Error('camera-unavailable');
   el.srcObject=stream;await el.play();
   if(run!==generation.current)return;
   setReady(true);
   const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});
   if(!ctx)throw new Error('camera-unavailable');
   const frame=()=>{
    if(run!==generation.current)return;
    try{
     if(el.readyState>=2&&el.videoWidth&&el.videoHeight){
      const scale=Math.min(1,640/Math.max(el.videoWidth,el.videoHeight));
      canvas.width=Math.max(1,Math.round(el.videoWidth*scale));canvas.height=Math.max(1,Math.round(el.videoHeight*scale));
      ctx.drawImage(el,0,0,canvas.width,canvas.height);
      const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
      const code=decoder(pixels.data,pixels.width,pixels.height,{inversionAttempts:'attemptBoth'});
      if(code?.data){try{openInvitation(code.data);return;}catch{
       if(lastInvalid.current!==code.data){lastInvalid.current=code.data;setCameraError('This is not a valid invitation for this Pruvs website.');}
      }}
     }
    }catch{cancel();setCameraError('Unable to scan the QR code. Try again or enter the invitation link.');setManual(true);return;}
    timer.current=window.setTimeout(frame,180);
   };
   frame();
  }catch(e){
   if(run!==generation.current){releaseCamera(stream);return;}
   cancel();setManual(true);
   setCameraError(e?.name==='NotAllowedError'||e?.name==='SecurityError'?'Camera access was denied. Allow camera access or enter the invitation link.':'Camera unavailable. Try again or enter the invitation link.');
  }
 }
 function toggleManual(){if(!manual)cancel();setManual(v=>!v);}
 return <div className="core-join-page join-invitation-page"><div className="core-join-icon"><ScanLine size={32}/></div><span className="core-overline">{t('YOUR SEAT IS READY')}</span><h1>{t('Join a shared bill')}</h1><p>{t('Scan the invitation QR code from the bill owner.')}</p>
  {!scanning&&<button type="button" className="primary full join-scan-primary" onClick={startCamera}><ScanLine size={23}/>{t('Scan invitation QR code')}</button>}
  {scanning&&<section className="join-camera" aria-label={t('Scan invitation QR code')}><video ref={video} playsInline muted autoPlay aria-label={t('Camera preview')}/><div className="join-camera-target" aria-hidden="true"/><p role="status">{t(ready?'Position the QR code inside the frame.':'Opening camera…')}</p><button className="secondary full" type="button" onClick={cancel}><X size={17}/>{t('Cancel scan')}</button></section>}
  {cameraError&&<p role="alert" className="join-camera-error">{t(cameraError)}</p>}
  <div className="join-option-divider"><span>{t('or')}</span></div>
  <button type="button" className="secondary full join-link-secondary" aria-expanded={manual} aria-controls="join-invitation-link" onClick={toggleManual}><Link2 size={18}/>{t('Enter invitation link')}</button>
  {manual&&<form id="join-invitation-link" onSubmit={submit}><label htmlFor="core-invite-url">{t('Invitation link')}</label><div className="core-join-input"><Link2 size={20}/><input id="core-invite-url" value={value} onChange={e=>{setValue(e.target.value);setError('');}} placeholder={t('https://pruvs.io/join/…')} required autoComplete="off" autoCapitalize="none" inputMode="url" spellCheck={false}/></div>{error&&<Message error={error}/>}<button className="primary full" type="submit">{t('Continue to bill')} <ArrowRight size={17}/></button></form>}
  <Link to="/" className="core-small-link">{t('Back to Home')}</Link>
 </div>;
}
