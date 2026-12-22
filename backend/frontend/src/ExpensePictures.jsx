import React,{useEffect,useRef,useState} from 'react';
import {receiptFile} from './receiptDownload.mjs';
import {headers} from './api';
import {getLocalReceipt} from './localReceipts';
import {getLanguage} from './i18n';
import {useApp} from './common';
import {Link} from 'react-router-dom';

export function FreeReceiptNotice(){
  return <p className="expense-warning no-print">{getLanguage()==='ro'?
    'În planul Free, fotografiile bonurilor nu se păstrează în cloud. Pentru a le include în PDF, adaugă manual fiecare fotografie în detaliile cheltuielii sau în secțiunea „Imagini ale bonurilor”. Fotografiile rămân pe dispozitiv și trebuie selectate din nou dacă redeschizi decontul.':
    'On the Free plan, receipt photos are not stored in the cloud. To include them in the PDF, manually add each photo in the expense details or under Receipt images. Photos stay on this device. Select them again if you reopen the report.'}</p>;
}

export function ManualPhoto({item,index,file,onChange,disabled=false}){
  const ro=getLanguage()==='ro';
  const [url,setUrl]=useState(''),[error,setError]=useState('');
  useEffect(()=>{
    if(!file){setUrl('');return}
    const next=URL.createObjectURL(file);setUrl(next);
    return()=>URL.revokeObjectURL(next);
  },[file]);
  const label=(file?(ro?'Înlocuiește fotografia':'Replace photo'):(ro?'Adaugă fotografia':'Add photo'))+' #'+(index+1);
  function select(e){
    const value=e.target.files?.[0];e.target.value='';
    if(!value)return;
    if(!/^image\/(jpeg|webp|png)$/.test(value.type)||value.size>12*1024*1024||!value.size){
      setError(ro?'Alege o imagine JPG, PNG sau WebP de maximum 12 MB.':'Choose a JPG, PNG or WebP image up to 12 MB.');return;
    }
    setError('');onChange(index,value);
  }
  return <figure className="expense-picture">
    <figcaption>#{index+1} · {item.merchant} · {item.expense_date} · {item.claimed_amount} {item.currency}</figcaption>
    <label>{label}<input disabled={disabled} type="file" aria-label={label} accept="image/jpeg,image/png,image/webp" onChange={select}/></label>
    {error&&<p role="alert">{error}</p>}
    {url&&<div className="expense-photo-scroll"><img src={url} alt={(ro?'Imagine bon ':'Receipt image ')+(index+1)}
      onError={()=>{onChange(index,null);setError(ro?'Imagine invalidă':'Invalid image')}}/></div>}
    {file&&<button disabled={disabled} type="button" onClick={()=>onChange(index,null)}>{ro?'Elimină fotografia':'Remove photo'}</button>}
  </figure>;
}

function Picture({item,index,uid,onChange,disabled}){
  const ro=getLanguage()==='ro';
  const [preview,setPreview]=useState(null);
  const [zoom,setZoom]=useState(false);
  const figure=useRef(null);
  useEffect(()=>{
    let url,disposed=false;
    const controller=new AbortController();
    async function load(){
      const local=uid&&!item.has_original?await getLocalReceipt(uid,item.case_id).catch(()=>null):null;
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
  if(preview&&!preview.url&&!preview.pdf)return <ManualPhoto {...{item,index,onChange,disabled}}/>;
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

export default function ExpensePictures({report,free,files,onChange,focus,disabled}){
  const {user}=useApp()||{};
  const [limit,setLimit]=useState(8);
  const ro=getLanguage()==='ro';
  const rows=report.items.map((item,index)=>({item,index})).filter(({item})=>
    item.case_id&&(item.can_view_scan??(item.kind==='receipt')));
  useEffect(()=>{
    if(!focus)return;
    const node=document.getElementById('report-photo-'+focus.number);
    node?.focus({preventScroll:true});
    node?.scrollIntoView?.({block:'center'});
  },[focus]);
  if(!report.items.length)return null;
  return <section id="expense-pictures" className="expense-pictures no-print">
    <h2>{ro?'Imagini ale bonurilor':'Receipt images'}</h2>
    {free&&<FreeReceiptNotice/>}
    {rows.length<report.items.length&&<p>{ro?'Fotografiile private ale altor utilizatori nu sunt incluse.':'Private scans from other accounts are excluded.'}</p>}
    {rows.filter(({index},position)=>position<limit||index+1===focus?.number).map(({item,index})=>
      <div key={index} id={'report-photo-'+(index+1)} tabIndex={-1}>
        {free||files[index]||item.has_original===false?
          <ManualPhoto item={item} index={index} file={files[index]} onChange={onChange} disabled={disabled}/>:
          <Picture item={item} index={index} uid={user?.id} onChange={onChange} disabled={disabled}/>}
      </div>)}
    {limit<rows.length&&<button onClick={()=>setLimit(n=>n+8)}>{ro?'Mai multe imagini':'More images'}</button>}
  </section>;
}
