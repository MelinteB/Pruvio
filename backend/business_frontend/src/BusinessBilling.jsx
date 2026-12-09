import React,{useEffect,useState} from 'react';
import {useBusinessLanguage} from './i18n.jsx';
import InlineError from './InlineError.jsx';

const API=(import.meta.env.VITE_API_BASE||'').replace(/\/$/,'');
async function billingRequest(token,path,method='GET',body){
  const res=await fetch(API+path,{method,headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})});
  const data=await res.json().catch(()=>({detail:'Unexpected billing response'}));
  if(res.status===401)window.dispatchEvent(new Event('pruvs-business-auth-expired'));
  if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Billing request failed');
  return data;
}
const money=(minor,currency='ron')=>minor==null?'—':(minor/100).toFixed(2)+' '+currency.toUpperCase();
function stripeDestination(value){
  const u=new URL(value);
  if(u.protocol!=='https:'||u.username||u.password||!(u.hostname==='stripe.com'||u.hostname.endsWith('.stripe.com')))throw Error('Unexpected Stripe destination.');
  window.location.assign(u.href);
}

function planTitle(plan,language){return plan?(language==='ro'?plan.name_ro:plan.name):'—'}
function period(plan,t){
  if(!plan)return '—';
  const n=plan.interval_count||1;
  return n===1?t(plan.interval||'month'):n+' '+t(plan.interval==='year'?'years':'months');
}

export default function MerchantBilling({token,role}){
  const {t,language}=useBusinessLanguage();
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  async function load(){setError('');try{setData(await billingRequest(token,'/v1/merchant/billing'));}catch(e){setError(e.message)}}
  useEffect(()=>{if(role==='owner')load();},[token,role]);
  async function action(path,body={}){
    setBusy(true);setError('');setNotice('');try{const result=await billingRequest(token,'/v1/merchant/billing/'+path,'POST',{...body,language});if(result.scheduled||result.cancelled){await load();setNotice(t(result.scheduled?'Downgrade scheduled for the end of the paid period.':'Scheduled downgrade cancelled.'));return;}stripeDestination(result.checkout_url||result.url);}catch(e){setError(e.message)}finally{setBusy(false)}
  }
  if(role!=='owner')return <section className="panel"><h2>{t('Subscription & billing')}</h2><p>{t('Only the merchant owner can access billing.')}</p></section>;
  const current=data?.plans?.find(x=>x.key===data?.plan);
  const state=new URLSearchParams(location.search).get('billing');
  const subscribed=Boolean(data?.plan&&!['canceled','none','incomplete_expired'].includes(data.status));
  const date=value=>value?new Date(value).toLocaleDateString(language==='ro'?'ro-RO':'en-GB'):'—';
  return <section className="panel pruvs-billing">
    <h2>{t('Subscription & billing')}</h2>
    <p>{t('Sandbox subscriptions. No real money is charged.')}</p>
    {state==='success'&&<p role="status">{t(data?.status==='active'?'Subscription payment verified.':'Checkout returned. Subscription activates only after verified Stripe payment. Refresh to check status.')}</p>}
    {state==='changed'&&<p role="status">{t('Upgrade submitted to Stripe. The higher plan becomes active as soon as payment is verified, not at renewal. Refresh to confirm the active plan.')}</p>}
    {state==='cancelled'&&<p role="status">{t('Checkout cancelled.')}</p>}
    {error&&<InlineError className="error-text" message={t(error)} onDismiss={()=>setError('')}/>}{notice&&<p role="status">{notice}</p>}
    <button className="btn outline" type="button" onClick={load}>{t('Refresh billing')}</button>
    {data&&<>
      {data.schema_ready===false&&<p role="status" className="info-banner">{t('Billing database migration pending. Plans are visible, but checkout is disabled.')}</p>}
      <h3>{t('Current subscription')}: {current?planTitle(current,language):t('No paid subscription')}</h3>
      <p>{t('Status')}: {t(data.status)}</p><p>{t(data.cancel_at_period_end?'Paid period ends':'Next billing renewal')}: {date(data.paid_through)}</p>{data.status==='active'&&current&&<p>{t('Current plan benefits are available now, during the paid period.')}</p>}
      {data.current_price&&<p>{t('Current recurring price')}: {money(data.current_price.price_minor,data.current_price.currency)} / {period(data.current_price,t)}</p>}
      {data.cancel_at_period_end&&<p>{t('Renewal is cancelled at the end of the paid period.')}</p>}
      {data.scheduled_downgrade?<div role="status"><p>{t('Scheduled downgrade')}: {planTitle(data.plans.find(p=>p.key===data.scheduled_downgrade.plan),language)} · {date(data.scheduled_downgrade.effective_at)}</p><p>{t('Your current plan remains active until the paid period ends.')}</p><button className="btn outline" type="button" disabled={busy} onClick={()=>{if(window.confirm(t('Cancel the scheduled downgrade?')))action('cancel-downgrade')}}>{t('Cancel scheduled downgrade')}</button></div>:data.pending_change&&<p role="status">{t('A subscription change is pending or scheduled. Use billing management to review it.')}</p>}
      {!data.allowance_enforcement&&<p>{t('Existing pilot access is not yet subject to paid plan limits.')}</p>}
      <div className="pruvs-billing-usage">
        {['locations','staff','programs'].map(k=><div key={k}><strong>{t(k)}</strong><p>{data.usage[k]} / {current?.[k]??'—'}</p></div>)}
        <div><strong>{t('AI credits')}</strong><p>{data.usage.ai_credits_consumed==null?t('Usage metering pending'):(data.usage.ai_credits_consumed+' / '+(current?.ai_credits??'—'))}</p><small>{t('Monthly UTC allowance')}</small></div>
      </div>
      <div className="pruvs-billing-plans">{data.plans.map(plan=>{
        const isCurrent=subscribed&&data.plan===plan.key&&data.current_price_id===plan.stripe_price_id;
        const rank={starter:0,growth:1,enterprise:2};const downgrade=subscribed&&rank[plan.key]<rank[data.plan];
        const exceeds=['locations','staff','programs'].some(k=>data.usage[k]>plan[k])||(!downgrade&&data.usage.ai_credits_consumed!=null&&data.usage.ai_credits_consumed>plan.ai_credits);
        const changeAllowed=subscribed&&data.status==='active'&&data.extension_ready&&!data.pending_change&&!data.cancel_at_period_end;
        return <article className="panel" key={plan.key}>
          <h3>{planTitle(plan,language)}</h3><h2>{money(plan.price_minor,plan.currency)} <small>/{period(plan,t)}</small></h2>
          <p>{language==='ro'?plan.description_ro:plan.description}</p>
          <ul>{['locations','staff','programs','ai_credits'].map(k=><li key={k}>{plan[k]} {t(k.replaceAll('_',' '))}</li>)}
          {(language==='ro'?plan.features_ro:plan.features_en)?.map((item,i)=><li key={'feature'+i}>{item}</li>)}</ul>
          <button type="button" className="btn primary" disabled={busy||!data.payment_available||!plan.stripe_ready||isCurrent||(subscribed&&(!changeAllowed||exceeds))}
            onClick={()=>{if(downgrade&&!window.confirm(t('Schedule downgrade at the end of the paid period?')+' '+date(data.paid_through)+' · '+planTitle(plan,language)+' · '+money(plan.price_minor,plan.currency)+' / '+period(plan,t)))return;action(subscribed?'change-plan':'checkout',{plan:plan.key,confirm_downgrade:downgrade})}}>{isCurrent?t('Current plan'):downgrade?t('Schedule downgrade'):subscribed&&rank[plan.key]>rank[data.plan]?t('Upgrade now'):subscribed?t('Review plan change'):t('Subscribe via Stripe')}</button>
          {subscribed&&!isCurrent&&exceeds&&<small>{t('Current usage exceeds this plan. Reduce usage before switching.')}</small>}
          {subscribed&&!isCurrent&&!data.extension_ready&&<small>{t('Extended subscription setup is pending.')}</small>}
        </article>})}</div>
      {subscribed&&<p>{t('Upgrades take effect after the prorated payment is verified. The full new recurring price applies at the next renewal. Only downgrades are scheduled for the end of the paid period.')}</p>}
      {data.has_customer&&<button type="button" className="btn outline" disabled={busy||!data.payment_available} onClick={()=>action('portal')}>{t('Manage payment method and renewal')}</button>}
      <h3>{t('Stripe payment invoices')}</h3><p>{t('Test payment documents only. Fiscal invoicing is not configured.')}</p>
      {!data.invoices.length?<p>{t('No payments recorded.')}</p>:<div className="pruvs-billing-table"><table><thead><tr>{['Date','Plan','Amount','Reconciliation','Invoice'].map(x=><th key={x}>{t(x)}</th>)}</tr></thead><tbody>
        {data.invoices.map(x=><tr key={x.invoice_id}><td>{date(x.paid_at)}</td><td>{planTitle(data.plans.find(p=>p.key===x.plan),language)}</td><td>{money(x.amount_paid,x.currency)}</td><td>{t(x.reconciliation_status)}</td><td>{x.hosted_invoice_url&&<a href={x.hosted_invoice_url} target="_blank" rel="noopener noreferrer">{t('View Stripe invoice')}</a>}</td></tr>)}
      </tbody></table></div>}
    </>}
  </section>;
}

export function BusinessFinance({token}){
  const {t,language}=useBusinessLanguage();
  const [data,setData]=useState(null),[outbox,setOutbox]=useState([]),[draft,setDraft]=useState({}),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [preview,setPreview]=useState(null),[matching,setMatching]=useState(null);
  async function match(invoiceId){setBusy(true);setError('');try{const result=await billingRequest(token,'/v1/platform/billing/invoices/'+encodeURIComponent(invoiceId)+'/reconcile','POST',{});await reload();setMatching(result.reconciliation);}catch(e){setError(e.message)}finally{setBusy(false)}}
  function downloadFiscalDraft(){
    const doc=preview?.preparation?.document;if(!doc)return;
    const url=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='pruvs-fiscal-draft-'+doc.reference.slice(0,16)+'.json';
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function showPreview(invoiceId){setBusy(true);setError('');try{setPreview(await billingRequest(token,'/v1/platform/billing/invoices/'+encodeURIComponent(invoiceId)+'/fiscal-preview'));}catch(e){setError(e.message)}finally{setBusy(false)}}
  async function reload(){
    setError('');try{
      const [finance,emails]=await Promise.all([billingRequest(token,'/v1/platform/billing/finance'),billingRequest(token,'/v1/platform/billing/email-outbox')]);
      setData(finance);setOutbox(emails);
      setDraft(Object.fromEntries(finance.plans.map(p=>[p.key,{...p,price:String(p.price_minor/100),attach:'',features_en:(p.features_en||[]).join('\n'),features_ro:(p.features_ro||[]).join('\n')}])));
    }catch(e){setError(e.message)}
  }
  useEffect(()=>{reload();},[token]);
  async function mutate(path,method,body){setBusy(true);setError('');try{await billingRequest(token,path,method,body);await reload();}catch(e){setError(e.message)}finally{setBusy(false)}}
  const set=(key,field,value)=>setDraft(old=>({...old,[key]:{...old[key],[field]:value}}));
  const max=Math.max(1,...(data?.subscriptions||[]).map(x=>x.count));
  return <section className="panel pruvs-billing">
    <h2>{t("Business subscription management")}</h2><p>{t("Sandbox data. Merchant payments to Pruvs only; loyalty discount reconciliation is separate.")}</p>
    <button className="btn outline" onClick={reload}>{t("Refresh")}</button>{error&&<p className="error-text" role="alert">{t(error)}</p>}
    {data&&<>
      {data.schema_ready===false&&<p role="status" className="info-banner">{t("Business billing database migration pending. Catalog is read-only.")}</p>}
      <h3>{t("Recorded payment totals")}</h3><div className="pruvs-billing-usage">{data.paid_invoices_by_currency.map(x=><article key={x.currency}><strong>{money(x.amount_minor,x.currency)}</strong><p>{x.count} {t('paid invoices')}</p></article>)}</div>
      {!data.paid_invoices_by_currency.length&&<p>{t("No paid invoices recorded.")}</p>}
      <h3>{t("Subscriptions by plan and status")}</h3>
      {data.subscriptions.map((x,i)=><div key={i} className="pruvs-billing-chart"><span>{x.plan?planTitle(data.plans.find(p=>p.key===x.plan),language):t('Unassigned')} · {t(x.status)}: {x.count}</span><progress max={max} value={x.count}/></div>)}
      {!data.subscriptions.length&&<p>{t("No merchant subscriptions recorded.")}</p>}
      <h3>{t("Provisional plan catalog")}</h3>
      {data.plans.map(p=>{const d=draft[p.key];if(!d)return null;return <details key={p.key}><summary>{planTitle(p,language)} · {money(p.price_minor,p.currency)} / {period(p,t)} · {p.stripe_ready?t('Price attached'):t('Unpublished')}</summary>
        <div className="pruvs-billing-usage">{['price','locations','staff','programs','ai_credits','interval_count'].map(k=><label key={k}>{t(k.replaceAll('_',' '))}<input type="number" min="1" step={k==='price'?'.01':'1'} value={d[k]} onChange={e=>set(p.key,k,e.target.value)}/></label>)}</div>
        <label>{t('Billing period')}<select value={d.interval} onChange={e=>set(p.key,'interval',e.target.value)}><option value="month">{t('month')}</option><option value="year">{t('year')}</option></select></label>
        {['name','name_ro','description','description_ro','features_en','features_ro'].map(k=><label key={k}>{t(({name:'Plan name (EN)',name_ro:'Plan name (RO)',description:'Description (EN)',description_ro:'Description (RO)',features_en:'Features (EN), one per line',features_ro:'Features (RO), one per line'})[k])}{k.startsWith('name')?<input value={d[k]} onChange={e=>set(p.key,k,e.target.value)}/>:<textarea value={d[k]} onChange={e=>set(p.key,k,e.target.value)}/>}</label>)}
        <p>{t('Feature descriptions are marketing text. Numeric limits control access. Price or period changes require publication of a new Stripe Price and do not reprice existing subscriptions.')}</p>
        <button className="btn outline" disabled={busy||!data.schema_ready||!data.extension_ready} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key,'PUT',{version:p.version,price:d.price,locations:d.locations,staff:d.staff,programs:d.programs,ai_credits:d.ai_credits,description:d.description,name:d.name,name_ro:d.name_ro,description_ro:d.description_ro,interval:d.interval,interval_count:d.interval_count,features_en:d.features_en.split('\n').map(x=>x.trim()).filter(Boolean),features_ro:d.features_ro.split('\n').map(x=>x.trim()).filter(Boolean)})}>{t("Save configuration")}</button>
        <button className="btn outline" disabled={busy||!data.schema_ready||!p.version} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key+'/publish','POST',{version:p.version})}>{t("Publish to Stripe sandbox")}</button>
        <label>{t("Sandbox Stripe Price ID")} <input value={d.attach} placeholder="price_..." onChange={e=>set(p.key,'attach',e.target.value)}/></label>
        <button className="btn outline" disabled={busy||!data.schema_ready||!d.attach||!p.version} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key+'/attach-price','POST',{version:p.version,price_id:d.attach})}>{t("Verify and attach")}</button>
      </details>})}
      <h3>{t("Invoice reconciliation")}</h3><p>{t("Stripe fee matching does not confirm bank payout or fiscal invoice submission.")}</p>
      <div className="pruvs-billing-table"><table><thead><tr>{['Merchant','Invoice','Cash paid','Stripe fee','Stripe net','Matching status','Fiscal status','Action'].map(k=><th key={k}>{t(k)}</th>)}</tr></thead><tbody>{data.invoices.map(x=><tr key={x.invoice_id}><td>{x.merchant_id}</td><td>{x.invoice_id}</td><td>{money(x.amount_paid,x.currency)}</td><td>{money(x.stripe_fee_minor,x.settlement_currency||x.currency)}</td><td>{money(x.stripe_net_minor,x.settlement_currency||x.currency)}</td><td>{t(x.reconciliation_status)}</td><td>{t(x.fiscal_status)}</td><td><button className="btn outline" disabled={busy} onClick={()=>match(x.invoice_id)}>{t("Match Stripe")}</button><button className="btn outline" disabled={busy} onClick={()=>showPreview(x.invoice_id)}>{t("Fiscal data preview")}</button></td></tr>)}</tbody></table></div>
      {matching&&<section className="panel"><h3>{t('Matching status')}: {t(matching.status)}</h3><p>{matching.invoice_id}</p><p>{t('Invoice total')}: {matching.invoice_total_minor==null?'—':(matching.invoice_total_minor/100).toFixed(2)+' '+((matching.currency)||'').toUpperCase()}</p><p>{t('Cash paid')}: {matching.cash_paid_minor==null?'—':(matching.cash_paid_minor/100).toFixed(2)+' '+((matching.currency)||'').toUpperCase()}</p><p>{t('Customer credit applied')}: {matching.customer_credit_applied_minor==null?'—':(matching.customer_credit_applied_minor/100).toFixed(2)+' '+((matching.currency)||'').toUpperCase()}</p><p>{t('Customer credit issued')}: {matching.customer_credit_issued_minor==null?'—':(matching.customer_credit_issued_minor/100).toFixed(2)+' '+((matching.currency)||'').toUpperCase()}</p><p>{t('Stripe fee')}: {matching.stripe_fee_minor==null?'—':(matching.stripe_fee_minor/100).toFixed(2)+' '+((matching.settlement_currency||matching.currency)||'').toUpperCase()}</p><p>{t('Stripe net')}: {matching.stripe_net_minor==null?'—':(matching.stripe_net_minor/100).toFixed(2)+' '+((matching.settlement_currency||matching.currency)||'').toUpperCase()}</p><p>{t('Stripe matching is not bank or fiscal reconciliation.')}</p><button type="button" onClick={()=>setMatching(null)}>{t('Close reconciliation')}</button></section>}
      {preview&&<section className="panel"><h3>{t("Non-fiscal sandbox preview")}</h3><p>{t('Stripe invoice')}: {preview.stripe_invoice_id}</p><p>{t('Total')}: {money(preview.total_minor,preview.currency)}</p>{preview.preparation&&<div className="panel"><h4>{t('Fiscal preparation')}</h4><p>{t('Preparation status')}: {t(preview.preparation.status)}</p><p>{t('Issuer')}: {preview.preparation.document.issuer.name||'—'}</p><p>{t('Customer')}: {preview.preparation.document.customer.name||'—'}</p><p>{t('Invoice total')}: {(preview.total_minor/100).toFixed(2)} {preview.currency?.toUpperCase()}</p><p>{t('Cash paid')}: {(preview.amount_paid_minor/100).toFixed(2)} {preview.currency?.toUpperCase()}</p><ul>{preview.preparation.blockers.map((x,i)=><li key={i}>{t(x)}</li>)}</ul><p>{t('Draft only. No fiscal number, provider issuance or ANAF submission.')}</p><button type="button" onClick={downloadFiscalDraft}>{t('Download accounting draft')}</button></div>}{preview.blockers.map((b,i)=><p key={i}>{t(b)}</p>)}<button className="btn outline" onClick={()=>setPreview(null)}>{t("Close preview")}</button></section>}
      <h3>{t("Email delivery")}</h3><div className="pruvs-billing-table"><table><thead><tr>{['Invoice','Recipient','State','Attempts','Action'].map(k=><th key={k}>{t(k)}</th>)}</tr></thead><tbody>{outbox.map(x=><tr key={x.id}><td>{x.invoice_id}</td><td>{t(x.recipient_role)}</td><td>{t(x.status)}</td><td>{x.attempts}</td><td><button className="btn outline" disabled={busy||x.status==='sent'||x.attempts>=5} onClick={()=>mutate('/v1/platform/billing/email-outbox/'+encodeURIComponent(x.id)+'/retry','POST',{})}>{t("Retry")}</button></td></tr>)}</tbody></table></div>
    </>}
  </section>;
}
