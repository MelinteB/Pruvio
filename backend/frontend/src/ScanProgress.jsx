import React, {useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import './ScanProgress.css';

export function scanPercent(upload, seconds, saving) {
  if (upload > 100) return 98;
  if (upload < 100) return Math.floor(Math.max(0,upload) / 5);
  // Only the upload is measurable. Reserve the last 5% for the server response.
  return Math.min(95, 20 + Math.floor(77 * (1 - Math.exp(-seconds / (saving ? 4 : 15)))));
}

export default function ScanProgress({upload, saving, ro, cancel, retryIn=0}) {
  const ref = useRef(null);
  const [seconds,setSeconds] = useState(0);
  const [remaining,setRemaining]=useState(retryIn);
  useEffect(()=>{
    setRemaining(retryIn);
    if(!retryIn)return;
    const end=Date.now()+retryIn*1000;
    const timer=setInterval(()=>setRemaining(Math.max(0,Math.ceil((end-Date.now())/1000))),250);
    return ()=>clearInterval(timer);
  },[retryIn]);
  const sent = !retryIn && upload >= 100;
  const label = (en,rom) => ro ? rom : en;
  useEffect(() => {
    const modal = ref.current;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    if (typeof modal.showModal === 'function') modal.showModal();
    else modal.setAttribute('open','');
    return () => {
      if (typeof modal.close === 'function') modal.close();
      else modal.removeAttribute('open');
      document.body.style.overflow = previous;
    };
  },[]);
  useEffect(() => {
    if (!sent) return;
    setSeconds(0);
    const start = Date.now();
    const timer = setInterval(() => setSeconds((Date.now()-start)/1000),250);
    return () => clearInterval(timer);
  },[sent]);
  const percent = scanPercent(upload, seconds, saving);
  const status = upload > 100 ? label('Finishing up','Finalizăm') : !sent ? label('Uploading receipt','Încărcăm bonul')
    : saving ? label('Saving your review','Salvăm modificările')
    : label('Reading your receipt','Citim bonul');
  const note = upload > 100 ? '' : !sent ? label('Upload','Încărcare')+' '+upload+'%'
    : seconds >= 25 ? label('Still waiting for the result. No need to rescan.','Așteptăm rezultatul. Nu scana din nou.')
    : saving ? label('Waiting for confirmation','Așteptăm confirmarea')
    : label('Long receipts can take more time.','Bonurile lungi pot dura mai mult.');
  return createPortal(<dialog ref={ref} className="scan-wait" aria-labelledby="scan-wait-title"
    onCancel={e=>{e.preventDefault();if(upload<=100) cancel();}}>
    <div className="scan-wait-body">
      {retryIn?<p role="timer">{remaining||retryIn} s</p>:<div className="scan-wait-meter" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}
        aria-label={label('Estimated progress','Progres estimat')}>
        <svg viewBox="0 0 200 200" aria-hidden="true">
          <circle cx="100" cy="100" r="94" opacity=".14"/>
          <circle cx="100" cy="100" r="94" pathLength="100" strokeDasharray="100" strokeDashoffset={100-percent}/>
        </svg>
        <strong>{percent}%</strong>
        <small>{label('Estimated','Estimativ')}</small>
      </div>}
      <h2 id="scan-wait-title" role="status">{retryIn?label('Scanning is busy','Serviciul de scanare este ocupat'):status}</h2>
      <p>{retryIn?label('We’ll retry once automatically. No scan credit was used.','Reîncercăm automat o singură dată. Nu s-a consumat niciun credit.'):note}</p>
      {upload <= 100 && <button type="button" className="secondary" onClick={cancel}>
        {sent ? label('Stop waiting','Oprește așteptarea') : label('Cancel upload','Anulează încărcarea')}
      </button>}
      {!retryIn && upload === 100 && <small>{label('Processing may continue. Check History before trying again.','Procesarea poate continua. Verifică istoricul înainte de a reîncerca.')}</small>}
    </div>
  </dialog>,document.body);
}
