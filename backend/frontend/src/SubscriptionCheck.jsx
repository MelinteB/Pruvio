import React, { useState } from 'react';
import { request } from './api';
import { getLanguage } from './i18n';

export default function SubscriptionCheck({userId}){
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState(null);
  const ro=getLanguage()==='ro';
  const copy=(en,local)=>ro?local:en;
  const labels={
    verified:copy('Subscription and access match','Abonamentul și accesul corespund'),
    override:copy('Admin-assigned access','Acces acordat de administrator'),
    mismatch:copy('Access differs','Acces diferit'),
    plan:copy('plan','plan'), expiry:copy('expiry date','data expirării'),
    access:copy('paid access missing','lipsește accesul plătit'),
    payment_required:copy('Open invoice','Factură neachitată'),
    restricted:copy('Plan changes restricted','Schimbarea planului este restricționată'),
    reconcile:copy('Billing records need syncing','Datele de plată necesită sincronizare'),
    review:copy('Manual review needed','Necesită verificare manuală'),
    not_required:copy('No active subscription','Fără abonament activ'),
    unavailable:copy('Check unavailable. Try again.','Verificare indisponibilă. Încearcă din nou.')
  };
  async function check(){
    if(busy)return;
    setBusy(true);
    setResult(null);
    try{
      const data=await request('/commerce/billing/admin/subscriptions/'+userId+'/check');
      setResult(data);
    }catch{setResult({state:'unavailable'});}
    finally{setBusy(false);}
  }
  return <>
    <button type="button" className="core-admin-table-link" disabled={busy} onClick={check}>
      {busy?copy('Checking…','Verificăm…'):copy('Check access','Verifică accesul')}
    </button>
    <small role="status">{result&&<>
      {labels[result.state]||labels.review}
      {!!result.differences?.length&&' · '+result.differences.map(key=>labels[key]).join(', ')}
      {result.checked_at&&<time dateTime={result.checked_at}> · {new Date(result.checked_at).toLocaleString(ro?'ro-RO':'en-GB')}</time>}
    </>}</small>
  </>;
}
