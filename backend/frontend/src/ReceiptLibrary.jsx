import React,{useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {ScanLine, Users, ReceiptText, MoreHorizontal, Clock3, CircleCheck, AlertCircle, Minus, Plus} from 'lucide-react';
import {headers,money} from './api';
import {t,getLanguage} from './i18n';
import {receiptFile,saveReceipt} from './receiptDownload.mjs';
import {getLocalReceipt} from './localReceipts';

export function Segments({label,options,value,select}){
  return <div className="library-tabs" role="group" aria-label={t(label)}>
    {options.map(([id,name])=><button type="button" key={id} aria-pressed={value===id}
      onClick={()=>select(id)}>{t(name)}</button>)}
  </div>
}

export function receiptInfo(entry){
  const {receipt,bills}=entry;
  const bill=bills.find(b=>b.status==='open')||bills[0];
  const mine=!!receipt||bills.some(b=>b.source_owned);
  const review=receipt?.status==='needs_review'||Math.abs(receipt?.receipt_total-receipt?.calculated_total)>.02;
  const status=review?'Check receipt':bill?.status==='open'?(bill.remaining_total>0?'To split':'In progress'):bill?.status==='settled'?'Closed':'';
  return {mine,bill,status,amount:receipt?.receipt_total??bill?.bill_total,currency:receipt?.currency||bill?.currency}
}

export function ReceiptRow({entry,formatDate,preferBill,children}){
  const {mine,bill,status,amount,currency}=receiptInfo(entry);
  const StatusIcon=status==='Check receipt'?AlertCircle:status==='Closed'?CircleCheck:Clock3;
  const to=mine&&(!preferBill||!bill?.token)?'/receipt/'+entry.id:'/bill/'+encodeURIComponent(bill?.token);
  return <article className="library-row">
    <Link to={to} className="library-link">
      <span className="library-icon" aria-hidden="true">{mine?<ScanLine/>:<Users/>}</span>
      <span className="library-copy">
        <strong>{entry.merchantName}</strong>
        <small>{formatDate(entry.date)} · {t(mine?'My scan':'Shared with me')}</small>
        {(status||bill)&&<small key={status}>
          {bill&&<span><Users size={14} aria-hidden="true"/> {bill.joined_participants_count||t('Shared')} </span>}
          {status&&<span><StatusIcon size={14} aria-hidden="true"/>{t(status)}</span>}
        </small>}
      </span>
      {amount!=null&&<strong className="library-amount">{money(amount,currency)}</strong>}
    </Link>
    <details className="library-menu">
      <summary aria-label={t('Receipt actions')+' · '+entry.merchantName}><MoreHorizontal/></summary>
      <div>{children}</div>
    </details>
  </article>
}

export function Original({receipt,id,uid}){
  const [file,setFile]=useState(null);
  const [status,setStatus]=useState('');
  const ro=getLanguage()==='ro';
  async function download(){
    setStatus('saving');
    try { setStatus(await saveReceipt(file)); }
    catch { setStatus('failed'); }
  }
  const [preview,setPreview]=useState(null);
  const [zoom,setZoom]=useState(1);
  useEffect(()=>{
    setFile(null);
    setStatus('');
    setPreview(null);
    let url,disposed=false;
    const controller=new AbortController();
    async function load(){
      const local=receipt.storage_mode==='local';
      const blob=local?(await getLocalReceipt(uid,id))?.blob:
        await fetch('/api/v1/receipts/'+id+'/original',{headers:headers(),signal:controller.signal,cache:'no-store'})
          .then(r=>r.ok?r.blob():null);
      if(disposed)return;
      const copy=receiptFile(blob,receipt.original_filename,id);
      setFile(copy);
      if(!copy?.type.startsWith('image/')){
        setPreview(false);return;
      }
      url=URL.createObjectURL(blob);
      setPreview(url);
    }
    if(receipt.storage_mode==='local'||receipt.original_available)load().catch(()=>{if(!disposed)setPreview(false)});
    else setPreview(false);
    return ()=>{disposed=true;controller.abort();if(url)URL.revokeObjectURL(url)}
  },[uid,id,receipt]);
  return <section className="original-view">
    <strong><ReceiptText size={17}/> {receipt.original_filename}</strong>
    {preview===null&&<p role="status">{t('Loading…')}</p>}
    {preview&&<>
      <div className="row">
        <button aria-label={t('Zoom out')} disabled={zoom<=1} onClick={()=>setZoom(zoom-.5)}><Minus/></button>
        {zoom*100}%
        <button aria-label={t('Zoom in')} disabled={zoom>=4} onClick={()=>setZoom(zoom+.5)}><Plus/></button>
      </div>
      <div className="original-scroll" tabIndex={0}><img src={preview} alt={t('Original receipt')} onError={()=>setPreview(false)} style={{width:zoom*100+'%',maxWidth:'none'}}/></div>
    </>}
    {preview===false&&file&&<p>{t('Open the saved copy to inspect this document.')}</p>}
    {file&&<button type="button" className="secondary" disabled={status==='saving'} onClick={download}>
      {status==='saving'?(ro?'Se salvează…':'Saving…'):t('Download saved copy')}
    </button>}
    {status==='saved'&&<p role="status">{ro?'Fișier salvat.':'File saved.'}</p>}
    {status==='started'&&<p role="status">{ro?'Descărcare pornită.':'Download started.'}</p>}
    {(status==='failed'||(preview===false&&!file))&&<p role="alert">
      {ro?'Fișierul nu a putut fi salvat. Redeschide bonul și încearcă din nou.':'Could not save this file. Reopen the receipt and try again.'}
    </p>}
  </section>
}
