import React,{useEffect,useRef,useState} from 'react';
import {receiptFile} from './receiptDownload.mjs';
import {headers} from './api';
import {getLocalReceipt} from './localReceipts';
import {getLanguage} from './i18n';
import {useApp} from './common';
import {Link} from 'react-router-dom';

function Picture({item,index,uid}){
  const ro=getLanguage()==='ro';
  const [preview,setPreview]=useState(null);
  const [zoom,setZoom]=useState(false);
  const figure=useRef(null);
  useEffect(()=>{
    let url,disposed=false;
    const controller=new AbortController();
    async function load(){
      const local=uid?await getLocalReceipt(uid,item.case_id).catch(()=>null):null;
      if(disposed)return;
      let blob=local?.blob;
      if(!blob){
        const res=await fetch('/api/v1/receipts/'+item.case_id+'/original',
          {headers:headers(),credentials:'same-origin',cache:'no-store',signal:controller.signal});
        if(!res.ok)throw Error();
        blob=await res.blob();
      }
      if(disposed)return;
      const copy=receiptFile(blob,item.filename,item.case_id);
      if(!copy?.type.startsWith('image/')){
        setPreview({pdf:copy?.type==='application/pdf'});return;
      }
      url=URL.createObjectURL(blob.slice(0,blob.size,copy.type));
      setPreview({url,local:!!local?.blob});
    }
    function start(){load().catch(()=>{if(!disposed)setPreview({})})}
    let observer;
    if(globalThis.IntersectionObserver){
      observer=new IntersectionObserver(entries=>{
        if(entries.some(entry=>entry.isIntersecting)){observer.disconnect();start()}
      },{rootMargin:'500px'});
      observer.observe(figure.current);
    }else start();
    return()=>{disposed=true;observer?.disconnect();controller.abort();if(url)URL.revokeObjectURL(url)};
  },[uid,item.case_id]);
  return <figure ref={figure} className="expense-picture">
    <figcaption>#{index+1} · {item.merchant} · {item.expense_date} · {item.claimed_amount} {item.currency}</figcaption>
    {!preview?<p role="status">{ro?'Se încarcă…':'Loading…'}</p>:preview.url?
      <><button type="button" aria-pressed={zoom} onClick={()=>setZoom(!zoom)} className="no-print">
        {zoom?(ro?'Micșorează':'Zoom out'):(ro?'Mărește':'Zoom in')}</button>
        <div className="expense-photo-scroll"><img src={preview.url} className={zoom?'zoomed':''}
          onError={()=>setPreview({})} alt={(ro?'Imagine bon ':'Receipt image ')+(index+1)}/></div>
        {preview.local&&<small>{ro?'Copie de pe dispozitiv. PDF-ul serverului include doar documentele disponibile pe server.':'Device copy. The server PDF includes only scans stored on the server.'}</small>}</>:
      <p>{preview.pdf?'PDF':(ro?'Imagine indisponibilă':'Image unavailable')} · <Link to={'/receipt/'+item.case_id}>{ro?'Vezi bonul':'View receipt'}</Link></p>}
  </figure>;
}

export default function ExpensePictures({report}){
  const {user}=useApp()||{};
  const [limit,setLimit]=useState(8);
  const ro=getLanguage()==='ro';
  const rows=report.items.map((item,index)=>({item,index})).filter(({item})=>
    item.case_id&&(item.can_view_scan??(item.kind==='receipt')));
  if(!report.items.length)return null;
  return <section className="expense-pictures no-print">
    <h2>{ro?'Imagini ale bonurilor':'Receipt images'}</h2>
    {rows.length<report.items.length&&<p>{ro?'Fotografiile private ale altor utilizatori nu sunt incluse.':'Private scans from other accounts are excluded.'}</p>}
    {rows.slice(0,limit).map(({item,index})=><Picture key={[user?.id,report.id,item.case_id].join('-')} item={item} index={index} uid={user?.id}/>)}
    {limit<rows.length&&<button onClick={()=>setLimit(n=>n+8)}>{ro?'Mai multe imagini':'More images'}</button>}
  </section>;
}
