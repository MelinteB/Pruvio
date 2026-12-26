import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {Camera,X} from 'lucide-react';
import {receiptFrame,receiptFocus,softText,paperAngle,unevenLight,priceFocus,receiptStill} from './receiptFrame.mjs';
import './receiptCamera.css';

const hints={
  manual:['Frame the receipt and take a photo','Încadrează bonul și fă o poză'],
  saving:['Saving photo…','Se salvează poza…'],
  loading:['Opening camera…','Se deschide camera…'],
  unavailable:['Live camera unavailable. Try the device camera.','Camera live nu este disponibilă. Încearcă aplicația camerei.'],
  angle:['Hold the phone parallel to the receipt','Ține telefonul paralel cu bonul'],
  glare:['Move away from glare or shadows','Evită reflexiile și umbrele'],
  dark:['Add more light','Ai nevoie de mai multă lumină'],
  contrast:['Use a darker background','Folosește un fundal mai închis'],
  find:['Show all four corners','Încadrează toate cele patru colțuri'],
  back:['Move back to include the edges','Îndepărtează telefonul pentru a include marginile'],
  closer:['Move closer','Apropie telefonul'],
  prices:['Check the prices on the right','Verifică prețurile din dreapta'],
  blur:['Hold still to focus','Ține telefonul nemișcat'],
  steady:['Hold steady','Ține telefonul nemișcat'],
  ready:['Ready','Gata'],
  error:['Try again or use the device camera','Încearcă din nou sau folosește camera telefonului']
};

// Quality feedback is advisory. Only the live video and save state gate capture.
function live(view){
  const track=view?.srcObject?.getVideoTracks?.()[0];
  return Boolean(view?.videoWidth && view.videoHeight && view.readyState>=2 &&
    !view.paused && !view.ended && track?.readyState!=='ended' && !track?.muted);
}
export function canCapture(frame,saving){
  return Boolean(frame.ratio && !saving);
}

export function CornerGuide({ratio,ready}){
  if(!ratio)return null;
  const width=100*ratio, arm=Math.min(width,100)*.065;
  return <svg aria-hidden="true" className="lens-guide" data-ready={ready}
    viewBox={'0 0 '+width+' 100'} preserveAspectRatio="xMidYMid meet">
    {[[1,1],[-1,1],[1,-1],[-1,-1]].map(([x,y])=>
      <path key={x+','+y} vectorEffect="non-scaling-stroke"
        d={'M '+(width*(x>0 ? .11 : .89)+x*arm)+' '+(y>0?6:94)+' h '+(-x*arm)+' v '+(y*arm)}/>)}
  </svg>
}

export default function ReceiptCamera({ro,busy,choose}){
  const [open,setOpen]=useState(false),[frame,setFrame]=useState({hint:'loading'});
  const [saving,setSaving]=useState(false);
  const enabled=canCapture(frame,saving||busy);
  const savingNow=useRef(false);
  const video=useRef(),dialog=useRef(),fallback=useRef();
  useEffect(()=>{
    if(!open)return;
    const view=video.current,modal=dialog.current;
    let disposed=false,stream,timer,previous,pending,count=0;
    modal.showModal();
    const closeOnHide=()=>{if(document.hidden)setOpen(false)};
    document.addEventListener('visibilitychange',closeOnHide);
    async function start(){
      try{
        stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{
          facingMode:{ideal:'environment'},width:{ideal:3840},height:{ideal:2160}
        }});
        if(disposed){stream.getTracks().forEach(track=>track.stop());return}
        view.srcObject=stream;
        await view.play();
        if(disposed)return;
        const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});
        let focus;
        try{focus=receiptFocus(stream.getVideoTracks()[0])}catch{/* Optional camera controls */}
        const patch=document.createElement('canvas'),detail=patch.getContext('2d',{willReadFrequently:true});
        function sample(){
          if(savingNow.current)return;
          if(!live(view)){
            previous=pending=undefined;
            count=0;
            setFrame({hint:'loading'});
            return;
          }
          const ratio=view.videoWidth/view.videoHeight;
          canvas.width=Math.round(240*Math.min(1,ratio));
          canvas.height=Math.round(240*Math.min(1,1/ratio));
          ctx.drawImage(view,0,0,canvas.width,canvas.height);
          const result=receiptFrame(ctx.getImageData(0,0,canvas.width,canvas.height),previous);
          if(result.hint==='ready'){
            const c=result.corners;
            focus?.(c,performance.now());
            const x=c.reduce((a,p)=>a+p[0],0)*view.videoWidth/4;
            const y=c.reduce((a,p)=>a+p[1],0)*view.videoHeight/4;
            patch.width=Math.max(1,Math.min(384,(c[1][0]-c[0][0])*view.videoWidth*.55));
            patch.height=Math.max(1,Math.min(256,(c[3][1]-c[0][1])*view.videoHeight*.45));
            detail.drawImage(view,patch.width/2-x,patch.height/2-y);
            const region=detail.getImageData(0,0,patch.width,patch.height);
            if(paperAngle(c))result.hint='angle';
            else if(unevenLight(region))result.hint='glare';
            else if(softText(region))result.hint='blur';
            else if(!priceFocus(c,view.videoWidth,view.videoHeight,(x,y,w,h)=>{
              patch.width=w;patch.height=h;
              detail.drawImage(view,x,y,w,h,0,0,w,h);
              return detail.getImageData(0,0,w,h);
            }))result.hint='prices';
          }
          previous=result.corners;
          // Ignore isolated changes in lighting, focus or position.
          count=pending===result.hint ? count+1 : 1;
          pending=result.hint;

          const stable=count>=2, hint=result.hint;
          setFrame(old=>{
            const next=stable?hint:old.ratio&&old.hint!=='ready'?old.hint:'steady';
            return old.ratio===ratio&&old.hint===next?old:{hint:next,ratio};
          });
        }
        function update(){
          try{sample()}catch{
            count=0;
            previous=pending=undefined;
            setFrame(live(view)?{hint:'manual',ratio:view.videoWidth/view.videoHeight}:{hint:'unavailable'});
          }
        }
        update();
        timer=setInterval(update,200);
      }catch{if(!disposed)setFrame({hint:'unavailable'})}
    }
    start();
    return ()=>{
      disposed=true;
      clearInterval(timer);
      document.removeEventListener('visibilitychange',closeOnHide);
      stream?.getTracks().forEach(track=>track.stop());
      view.srcObject=null;
      modal.close();
    };
  },[open]);
  async function capture(){
    const view=video.current;
    if(!enabled||savingNow.current||!live(view))return;
    savingNow.current=true;
    setSaving(true);
    try{
      const canvas=document.createElement('canvas');
      canvas.width=view.videoWidth;
      canvas.height=view.videoHeight;
      canvas.getContext('2d').drawImage(view,0,0);
      const encode=q=>new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',q));
      const track=view.srcObject?.getVideoTracks?.()[0];
      let blob=await receiptStill(track,canvas.width,canvas.height) || await encode(.97);
      if(blob?.size>10*1024*1024)blob=await encode(.86);
      if(!blob?.size||blob.size>10*1024*1024)throw Error();
      if(video.current!==view)return;
      choose(new File([blob],'receipt-'+Date.now()+'.jpg',{type:'image/jpeg'}));
      setOpen(false);
    }catch{setFrame({...frame,hint:'error'})}
    finally{savingNow.current=false;setSaving(false)}
  }
  const label=ro?'Fă o poză':'Take photo';
  return <>
    <button type="button" className="primary pruvs-v7150-camera" disabled={busy}
      onClick={()=>{
        if(!navigator.mediaDevices?.getUserMedia||!window.HTMLDialogElement)return fallback.current.click();
        setFrame({hint:'loading'});setOpen(true);
      }}><Camera size={17}/> {label}</button>
    <input style={{display:"none"}} ref={fallback} type="file" accept="image/*" capture="environment"
      aria-label={ro?'Fotografiază bonul':'Take a receipt photo'}
      onChange={e=>{choose(e.target.files[0]);e.target.value=''}}/>
    {open&&createPortal(<dialog className="receipt-lens" ref={dialog} onCancel={()=>setOpen(false)} aria-label={label}>
      <header><span role="status">{hints[saving?'saving':frame.hint][ro?1:0]}</span>
        <button type="button" aria-label={ro?'Închide':'Close'} disabled={saving} onClick={()=>setOpen(false)}><X/></button>
      </header>
      <div className="lens-stage">
        <video ref={video} muted playsInline/>
        {frame.ratio&&!saving&&frame.hint!=='ready'&&<span className="lens-manual">
          {ro?'Poți fotografia și fără detectare':'You can take a photo without detection'}
        </span>}
        {frame.ratio&&<CornerGuide ratio={frame.ratio} ready={frame.hint==='ready'}/>} 
      </div>
      <details className="lens-tips">
        <summary>{ro?'Sfaturi pentru o poză clară':'Tips for a clear photo'}</summary>
        <ul>{(ro?[
          'Șterge lentila și netezește bonul pe o suprafață mată, închisă la culoare.',
          'Folosește lumină difuză din lateral. Evită blițul și umbra mâinii.',
          'Fotografiază un singur bon de sus. Include primul articol, prețurile din dreapta și totalul.',
          'Pentru bonuri lungi, ține telefonul pe verticală și ridică-l până vezi toate marginile. Evită zoomul digital.',
          'Pentru text șters, verifică cifrele în previzualizare. Încearcă și camera telefonului la rezoluție maximă.'
        ]:[
          'Wipe the lens. Flatten the receipt on a dark, matte surface.',
          'Use soft light from the side. Avoid flash and hand shadows.',
          'Photograph one bill from directly above. Include the first item, right-hand prices and total.',
          'For long bills, use portrait orientation and raise the phone until all edges fit. Avoid digital zoom.',
          'For faded print, check digits in the preview. Try the device camera at full resolution.'
        ]).map(tip=><li key={tip}>{tip}</li>)}</ul>
      </details>
      <footer>
        <button type="button" disabled={saving} onClick={()=>{setOpen(false);fallback.current.click()}}>
          {ro?'Camera telefonului':'Device camera'}
        </button>
        <button type="button" disabled={!enabled} data-ready={frame.hint==='ready'} className="lens-shutter" onClick={capture}><Camera/> {saving?hints.saving[ro?1:0]:label}</button>
      </footer>
    </dialog>,document.body)}
  </>;
}
