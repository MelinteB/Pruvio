import React,{useEffect,useRef,useState} from 'react';
import {ScanLine,X} from 'lucide-react';
import {useBusinessLanguage} from './i18n.jsx';
import {makeVoucherDecoder,normalizeVoucherCode} from './campaignQR.js';
import './campaign-qr.css';
export default function CampaignQRScanner({onCode,onClose,onPhoto}){
 const {t}=useBusinessLanguage(),video=useRef(null),callbacks=useRef({onCode,onClose});callbacks.current={onCode,onClose};
 const dialog=useRef(null),[state,setState]=useState('starting'),[invalid,setInvalid]=useState(false);
 useEffect(()=>{
  let stopped=false,stream=null,timer=null;
  const release=()=>{clearTimeout(timer);stream?.getTracks().forEach(track=>track.stop())};
  const dispose=()=>{stopped=true;release()};
  const hidden=()=>{if(document.hidden){dispose();callbacks.current.onClose()}};
  document.addEventListener('visibilitychange',hidden);
  const el=dialog.current;if(el&&!el.open)el.showModal();
  async function start(){
   try{
    const camera=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:1280},height:{ideal:720}},audio:false});
    if(stopped){camera.getTracks().forEach(track=>track.stop());return}
    stream=camera;video.current.srcObject=stream;await video.current.play();
    const decode=await makeVoucherDecoder(),canvas=document.createElement('canvas');
    if(stopped)return;setState('ready');
    async function tick(){
     if(stopped)return;
     try{
      const value=await decode(video.current,canvas);
      if(stopped)return;
      if(normalizeVoucherCode(value)){dispose();callbacks.current.onCode(value);return;}
      if(value)setInvalid(true);
     }catch{}
     if(!stopped)timer=setTimeout(tick,250);
    }
    tick();
   }catch{if(!stopped){release();setState('error')}}
  }
  start();
  return()=>{dispose();document.removeEventListener('visibilitychange',hidden);if(el?.open)el.close()};
 },[]);
 return <dialog ref={dialog} className="campaign-qr-dialog" aria-label={t('Scan campaign QR')} onCancel={e=>{e.preventDefault();onClose()}}>
  <header><h2><ScanLine size={21}/>{t('Scan campaign QR')}</h2><button type="button" className="icon-btn" aria-label={t('Close scanner')} onClick={onClose}><X size={21}/></button></header>
  <div className="campaign-qr-camera"><video ref={video} playsInline muted autoPlay aria-label={t('Scan campaign QR')}/><span aria-hidden="true" className="campaign-qr-guide"/></div>
  <p role="status">{t(state==='starting'?'Starting camera…':state==='error'?'Camera unavailable. Scan a photo or enter the code manually.':invalid?'This is not a Pruvs campaign reward QR. Scan the voucher from the customer wallet.':'Point the camera at the entire voucher QR.')}</p>
  <button type="button" className="btn outline" onClick={onPhoto}>{t('Scan from photo')}</button>
 </dialog>;
}
