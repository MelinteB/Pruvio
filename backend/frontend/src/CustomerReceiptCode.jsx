import {useReceiptPosition,point,outside} from './receiptPosition';
import React,{useEffect,useState} from 'react';
import {send,request} from './api';
import {getLocalReceipt} from './localReceipts';
import {ShieldCheck,X,ReceiptText} from 'lucide-react';
import './customer-code-v12.css';
import {t,getLanguage} from './i18n';

const MAX_SECURE_PHOTO=6_000_000;
const IMAGE_TYPES=['image/jpeg','image/png','image/webp'];
const LOCATION_TEST_MODE=import.meta.env.VITE_PRUVS_LOCATION_TEST_MODE==='true';

/** Use the image saved during Scan; never ask the customer to upload it again. */
export async function savedReceiptPhoto(userId,caseId,storageMode) {
  if(!userId||!caseId)return null;
  let saved;
  try {saved=await getLocalReceipt(userId,caseId);}
  catch (error){
    if(storageMode==='local')throw new Error('Device receipt storage is unavailable. Open this receipt on the device used for scanning.');
    return null; // Cloud original remains accessible to the Core server.
  }
  if(!saved?.blob){
    if(storageMode==='local')throw new Error('The scanned receipt photo is missing from this device. Reopen the device used for the scan.');
    return null;
  }
  const blob=saved.blob;
  if(!IMAGE_TYPES.includes(blob.type)){
    if(storageMode==='local')throw new Error('This saved document is a PDF. For this pilot, scan the receipt as a JPG or PNG image.');
    return null;
  }
  if(blob.size>MAX_SECURE_PHOTO){
    if(storageMode==='local')throw new Error('The saved image exceeds the secure 6 MB receipt-sharing limit. Please crop it and scan again.');
    return null;
  }
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onerror=()=>reject(new Error('Could not read the original scanned receipt from this device.'));
    reader.onload=()=>resolve(String(reader.result).split(',')[1]||'');
    reader.readAsDataURL(blob);
  });
}

/** Customer-consented submission. Reward QR appears only after package approval. */
export default function CustomerReceiptCode({caseId,programs=[],existingClaim=null,onFinished,userId=null,storageMode=null}){
  const [open,setOpen]=useState(false),[consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [eligibility,setEligibility]=useState(null),[program,setProgram]=useState('');
  const ro=getLanguage()==='ro';
  const policy=eligibility?.location;
  const needsLocation=eligibility?.eligible===true&&(policy?.required??LOCATION_TEST_MODE);
  const saved=needsLocation?policy?.saved_receipt:null;
  const strict=policy?.allow_manual===false;
  const position=useReceiptPosition(open&&needsLocation&&!saved,userId,caseId,strict);
  const loc=position.state;
  const coords=point(loc);
  const center=point(policy?.store);
  const distant=outside(coords,center,policy?.radius_m);
  const needGps=policy?.allow_manual===false&&(!loc.gps||outside(loc.gps,center,policy.radius_m));
  const blocked=needsLocation&&(saved?saved.in_range!==true:(!coords||distant||needGps||loc.loading));
  const chosen=programs.some(item=>item.program.id===program)?program:programs[0]?.program?.id||'';
  useEffect(()=>{
    if(!open||!chosen)return;
    let active=true;setEligibility(null);
    request(`/loyalty/receipts/${encodeURIComponent(caseId)}/customer-code-v12/eligibility?program_id=${encodeURIComponent(chosen)}`,{method:'GET'})
      .then(data=>{if(active)setEligibility(data)}).catch(e=>{if(active){setEligibility({eligible:false});setError(e.message)}});
    return()=>{active=false};
  },[open,chosen,caseId]);
  if(existingClaim?.status==='pending')return <small role="status">{t("Receipt submitted · awaiting complete package review.")}</small>;
  if(existingClaim?.status==='approved')return <small role="status">{t("Receipt approved · included in your reward.")}</small>;
  if(existingClaim?.status==='rejected')return <small role="status">{t("Receipt rejected")}{existingClaim.rejection_reason?' · '+existingClaim.rejection_reason:''}{t(". Choose another saved receipt.")}</small>;
  if(!programs.length)return null;
  async function submit(event){
    event.preventDefault();if(blocked||!consent||busy||eligibility?.eligible!==true)return;
    setBusy(true);setError('');
    try{
      const photo_base64=await savedReceiptPhoto(userId,caseId,storageMode);
      await send('/loyalty/receipts/'+encodeURIComponent(caseId)+'/submit-to-campaign',{
        program_id:chosen,share_consent:true,photo_base64,
        ...(needsLocation&&!saved?{...coords,location_source:loc.source,gps:loc.gps}:{} )
      });
      setOpen(false);setConsent(false);onFinished?.();
    }catch(e){setError(needsLocation&&e.message==='This loyalty request is not eligible.'?(ro?'Bon respins. Verifică locația și detaliile bonului.':'Receipt declined. Check the location and receipt details.'):e.message||'Receipt submission failed.')}finally{setBusy(false)}
  }
  return <>
    <button className="primary pruvs-v12-open" type="button" onClick={()=>{setError('');setConsent(false);setEligibility(null);setOpen(true)}}><ReceiptText size={17}/> {t("Add receipt to campaign")}</button>
    {open&&<div className="pruvs-v12-overlay" role="presentation"><section className="pruvs-v12-dialog" role="dialog" aria-modal="true" aria-label={t("Submit receipt to campaign")} onKeyDown={event=>{if(event.key==='Escape'&&!busy)setOpen(false)}}>
      <header className="pruvs-v12-header"><div className="pruvs-v12-heading"><h2>{t("Submit receipt to campaign")}</h2></div><button type="button" className="pruvs-v12-close" aria-label={t("Close submission")} disabled={busy} onClick={()=>setOpen(false)}><X size={19}/></button></header>
      <form className="pruvs-v12-form" onSubmit={submit}>
        <p>{t("Your saved receipt will be sent securely to the merchant. When all required receipts are collected, the complete package enters review.")}</p>
        <label className="pruvs-v12-field">{t("Joined loyalty program")}<select value={chosen} onChange={event=>{setEligibility(null);setError('');setProgram(event.target.value)}}>{programs.map(item=><option key={item.program.id} value={item.program.id}>{item.program.title}</option>)}</select></label>
        {!eligibility&&<p role="status">{t("Checking receipt eligibility…")}</p>}
        {!needsLocation&&eligibility?.message&&<p role={eligibility.eligible?'status':'alert'}>{eligibility.message}</p>}
        <div className="pruvs-v12-scanned"><ReceiptText size={20}/><div><strong>{t("Receipt photo ready")}</strong><p>{t("We use the original saved image. No additional upload is needed.")}</p></div></div>
        {needsLocation&&<div className="receipt-position">
          <strong>{ro?'Locația bonului':'Receipt location'}</strong>
          <small>{ro?'Pruvs verifică distanța la trimitere. Coordonatele nu sunt afișate comerciantului.':'Pruvs checks distance on submission. The merchant cannot see your coordinates.'}</small>
          {saved?<small role="status">{saved.source==='admin'?
            (ro?'Locație adăugată de administrator':'Location added by an administrator'):
            (ro?'GPS salvat la scanare':'Saved scan GPS')}</small>:<>
          <small role="status">{loc.loading?t("Finding location…"):loc.failed&&strict?(ro?'GPS indisponibil. Permite accesul la locație sau solicită ajutorul unui administrator.':'GPS unavailable. Allow location access or ask an administrator for help.'):loc.failed?(ro?'GPS indisponibil. Reîncearcă sau verifică datele.':'GPS unavailable. Retry or check the fields.'):
            loc.source==='scan'?(ro?'GPS salvat la scanare':'Saved scan GPS'):loc.source==='manual'?(ro?'Modificat manual':'Edited manually'):(ro?'Locația actuală. Verifică locul scanării.':'Current GPS. Check this matches the scan location.')}
            {!loc.loading&&loc.source==='current'&&Number.isFinite(loc.accuracy)&&' ±'+Math.ceil(loc.accuracy)+' m'}</small>
          {!strict&&<div className="receipt-pair">{['latitude','longitude'].map(key=><label key={key}>{t(key==='latitude'?'Latitude':'Longitude')}
            <input type="text" inputMode="text" autoComplete="off" required disabled={busy} value={loc[key]} onChange={e=>{setError('');position.edit(key,e.target.value)}}/>
          </label>)}</div>}
          <button type="button" className="secondary" disabled={busy||loc.loading} onClick={()=>{setError('');position.refresh()}}>{ro?'Actualizează prin GPS':'Refresh GPS'}</button>
          </>}
          {(saved||!loc.loading)&&blocked&&<small role="alert">{!saved&&!coords&&!strict?(ro?'Introdu latitudinea (±90) și longitudinea (±180).':'Enter latitude (±90) and longitude (±180).'):saved||distant?
            (ro?'Locația este în afara razei permise de ':'Location is outside the allowed radius of ')+policy.radius_m+' m.':
            (ro?'Este necesară o citire GPS în raza permisă.':'A GPS reading inside the allowed radius is required.')}</small>}
        </div>}
        <label className="pruvs-v12-consent"><input type="checkbox" checked={consent} onChange={event=>setConsent(event.target.checked)}/><span><strong>{t("I agree to share this receipt with the selected merchant.")}</strong><small>{t("Only the receipt preview, merchant name, date and amount are shared for review.")}</small></span></label>
        <p className="pruvs-v12-notice"><ShieldCheck size={16}/> {t("Your voucher QR is available only after the merchant approves the complete package.")}</p>
        {error&&<p role="alert" className="pruvs-v12-error">{error}</p>}
        <div className="pruvs-v12-actions"><button type="button" className="secondary" disabled={busy} onClick={()=>setOpen(false)}>{t("Cancel")}</button><button type="submit" className="primary" disabled={busy||!consent||eligibility?.eligible!==true||blocked}>{t(busy?'Submitting…':'Submit receipt')}</button></div>
      </form>
    </section></div>}
  </>;
}
