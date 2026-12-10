import React,{useEffect,useRef,useState} from 'react';
import {Bell} from 'lucide-react';
import {fetchReceiptPackages} from './ReceiptInbox.jsx';
import {useBusinessLanguage} from './i18n.jsx';
export default function ReceiptPackageNotifications({token,onOpen}){
  const {t}=useBusinessLanguage();
  const [count,setCount]=useState(0),[newPackage,setNewPackage]=useState(false);
  const previous=useRef(new Set());
  useEffect(()=>{
    let active=true,inFlight=false;previous.current=new Set();setCount(0);setNewPackage(false);
    async function poll(){
      if(document.hidden||inFlight)return;
      inFlight=true;
      try{
        const packages=await fetchReceiptPackages(token);
        if(!active)return;
        const ready=packages.filter(pack=>pack.ready_for_review);
        const keys=new Set(ready.map(pack=>pack.program_id+'|'+pack.consumer_id+'|'+pack.items.map(item=>item.claim_id).sort().join(',')));
        if([...keys].some(key=>!previous.current.has(key)))setNewPackage(true);
        previous.current=keys;setCount(ready.length);
      }catch{ /* The inbox provides a retry action when its service is unavailable. */ }
      finally{inFlight=false}
    }
    poll();const timer=window.setInterval(poll,20000);
    document.addEventListener('visibilitychange',poll);
    return()=>{active=false;window.clearInterval(timer);document.removeEventListener('visibilitychange',poll)};
  },[token]);
  return <div className="receipt-package-notifications">
    <button type="button" className={'btn outline'+(newPackage?' has-new-package':'')} onClick={()=>{setNewPackage(false);onOpen()}} aria-label={t('{count} receipt packages ready for review',{count})}><Bell size={18}/>{count>0&&<b>{count}</b>}</button>
    {newPackage&&count>0&&<span role="status">{t('A complete receipt package is ready for review.')}</span>}
  </div>;
}
