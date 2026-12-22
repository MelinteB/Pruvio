import React,{createContext,useCallback,useEffect,useRef,useState} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {request,send,headers} from './api';
import {getLanguage} from './i18n';
import {saveExpense} from './expenseTools';
import './pdfQueue.css';

export const PdfContext=createContext(null);
const path='/expenses/pdf-jobs';
const active=j=>['queued','running'].includes(j?.state);
export default function PdfQueue({uid,children}){
  const ro=getLanguage()==='ro';
  const [job,setJob]=useState(null), [sending,setSending]=useState(false);
  const key='pruvs:pdf-dismissed:'+uid;
  const [dismissed,setDismissed]=useState(()=>{
    try{return localStorage.getItem(key)}catch{return null}
  });
  const [error,setError]=useState('');
  function dismiss(id){
    if(id==null)return;
    setDismissed(String(id));
    try{localStorage.setItem(key,String(id))}catch{/* Keep the in-memory dismissal. */}
  }
  useEffect(()=>{
    function sync(e){if(e.key===key)setDismissed(e.newValue)}
    window.addEventListener('storage',sync);
    return ()=>window.removeEventListener('storage',sync);
  },[key]);
  const lock=useRef(false), generation=useRef(0);
  const location=useLocation();
  const target=new URLSearchParams(location.search).get('pdf');
  const refresh=useCallback(async()=>{
    if(!uid||lock.current||document.hidden)return;
    const seq=++generation.current;
    try{
      const latest=await request(path);
      if(seq===generation.current)setJob(latest);
    }catch(e){if(e.status===401)setJob(null)}
  },[uid]);
  useEffect(()=>{
    if(!uid)return;
    refresh();
    const timer=setInterval(refresh,active(job)?3000:60000);
    window.addEventListener('focus',refresh);
    document.addEventListener('visibilitychange',refresh);
    return ()=>{++generation.current;clearInterval(timer);window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',refresh)};
  },[refresh,job?.state,target]);
  useEffect(()=>{
    if(!job||active(job))return;
    window.dispatchEvent(new Event('pruvs:inbox-updated'));
  },[job?.id,job?.state]);
  async function run(action){
    if(lock.current||active(job))return;
    lock.current=true;++generation.current;setSending(true);setError('');
    try{await action()}catch(e){
      if(e.status===404||e.status===409)setJob(null);
      setError(e.status===409?(ro?'Redeschide decontul actualizat.':'Reopen the updated report.'):
        (ro?'Descarcă din nou sau verifică conexiunea.':'Try downloading again or check your connection.'));
    }finally{lock.current=false;setSending(false)}
  }
  async function download(j){
    const res=await fetch('/api/v1'+path+'/'+j.id+'/download',{credentials:'same-origin',cache:'no-store',headers:headers()});
    if(!res.ok)throw Object.assign(Error(),{status:res.status});
    const blob=await res.blob();
    if(!blob.size||!blob.type.startsWith('application/pdf'))throw Error();
    if(await saveExpense(blob,'pruvs-expense-'+j.report_id+(j.scans?'':'-summary')+'.pdf'))dismiss(j.id);
  }
  function start(report,scans){
    return run(async()=>{
      if(job?.state==='ready'&&job.report_id===report.id&&job.revision===(report.revision||0)&&job.scans===scans&&job.lang===getLanguage()&&Date.parse(job.expires)>Date.now())return download(job);
      const next=await send(path,{report_id:report.id,revision:report.revision||0,scans,lang:getLanguage()});
      setJob(next);
    });
  }
  const busy=sending||active(job);
  const show=job&&dismissed!==String(job.id);
  return <PdfContext.Provider value={{busy,start,run,job}}>
    {children}
    {(show||error)&&<aside className="pdf-toast no-print" role="status" aria-live="polite">
      <div><strong>{error||(ro?'Decont':'Report')+' #'+job.report_id}</strong>
      {!error&&<div>{active(job)?(ro?'Pregătim PDF-ul. Poți continua să folosești aplicația.':'Preparing the PDF. You can keep using the app.'):
        job.state==='ready'?(ro?'PDF-ul este gata pentru descărcare.':'Your PDF is ready to download.'):(ro?'Generarea a eșuat. Redeschide decontul și reîncearcă.':'PDF failed. Reopen the report and retry.')}</div>}</div>
      {show&&job.state==='ready'&&<button disabled={busy} onClick={()=>run(()=>download(job))}>{ro?'Descarcă PDF':'Download PDF'}</button>}
      {show&&job.state==='failed'&&<Link to={'/expenses/'+job.report_id} onClick={()=>dismiss(job.id)}>{ro?'Deschide':'Open'}</Link>}
      <button aria-label={ro?'Închide':'Close'} onClick={()=>{dismiss(job?.id);setError('')}}>×</button>
    </aside>}
  </PdfContext.Provider>
}
