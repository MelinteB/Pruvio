import React,{useEffect,useState} from 'react';
import {useBusinessLanguage} from './i18n.jsx';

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

export default function MerchantBilling({token,role}){
  const {t}=useBusinessLanguage();
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function load(){setError('');try{setData(await billingRequest(token,'/v1/merchant/billing'));}catch(e){setError(e.message)}}
  useEffect(()=>{if(role==='owner')load();},[token,role]);
  async function action(path,body={}){
    setBusy(true);setError('');try{const result=await billingRequest(token,'/v1/merchant/billing/'+path,'POST',body);stripeDestination(result.checkout_url||result.url);}catch(e){setError(e.message)}finally{setBusy(false)}
  }
  if(role!=='owner')return <section className="panel"><h2>{t('Subscription & billing')}</h2><p>{t('Only the merchant owner can access billing.')}</p></section>;
  const current=data?.plans?.find(x=>x.key===data?.plan);
  const state=new URLSearchParams(location.search).get('billing');
  return <section className="panel pruvs-billing">
    <h2>{t('Subscription & billing')}</h2>
    <p>{t('Sandbox pricing preview. No live payments. Included usage is not enforced during this pilot.')}</p>
    {state==='success'&&<p role="status">{t('Checkout returned. Subscription activates only after verified Stripe payment. Refresh to check status.')}</p>}
    {state==='cancelled'&&<p role="status">{t('Checkout cancelled.')}</p>}
    {error&&<p className="error-text" role="alert">{error}</p>}
    <button className="btn outline" type="button" onClick={load}>{t('Refresh billing')}</button>
    {data&&<>
      {data.schema_ready===false&&<p role="status" className="info-banner">{t('Billing database migration pending. Plans are visible, but checkout is disabled.')}</p>}
      <h3>{t('Current subscription')}: {current?.name||t('No paid subscription')}</h3>
      <p>{t('Status')}: {data.status} · {data.paid_through?new Date(data.paid_through).toLocaleDateString():'—'}</p>
      <div className="pruvs-billing-usage">
        {['locations','staff','programs'].map(k=><div key={k}><strong>{t(k)}</strong><p>{data.usage[k]} / {current?.[k]??'—'}</p></div>)}
        <div><strong>{t('AI credits')}</strong><p>{t('Usage metering pending')}</p></div>
      </div>
      <div className="pruvs-billing-plans">{data.plans.map(plan=><article className="panel" key={plan.key}>
        <h3>{plan.name}</h3><h2>{money(plan.price_minor,plan.currency)} <small>/{t('month')}</small></h2>
        <p>{plan.description}</p><ul>{['locations','staff','programs','ai_credits'].map(k=><li key={k}>{plan[k]} {t(k.replaceAll('_',' '))}</li>)}</ul>
        <button type="button" className="btn primary" disabled={busy||!data.payment_available||!plan.stripe_ready||Boolean(data.plan&& !['canceled','none','incomplete_expired'].includes(data.status))} onClick={()=>action('checkout',{plan:plan.key})}>{data.plan===plan.key?t('Current plan'):t('Subscribe via Stripe')}</button>
      </article>)}</div>
      {data.has_customer&&<button type="button" className="btn outline" disabled={busy||!data.payment_available} onClick={()=>action('portal')}>{t('Manage payment method and renewal')}</button>}
      <h3>{t('Stripe payment invoices')}</h3><p>{t('Test payment documents only. Fiscal invoicing is not configured.')}</p>
      {!data.invoices.length?<p>{t('No payments recorded.')}</p>:<div className="pruvs-billing-table"><table><thead><tr>{['Date','Plan','Amount','Reconciliation','Invoice'].map(x=><th key={x}>{t(x)}</th>)}</tr></thead><tbody>
        {data.invoices.map(x=><tr key={x.invoice_id}><td>{new Date(x.paid_at).toLocaleDateString()}</td><td>{x.plan}</td><td>{money(x.amount_paid,x.currency)}</td><td>{x.reconciliation_status}</td><td>{x.hosted_invoice_url&&<a href={x.hosted_invoice_url} target="_blank" rel="noopener noreferrer">{t('View Stripe invoice')}</a>}</td></tr>)}
      </tbody></table></div>}
    </>}
  </section>;
}

export function BusinessFinance({token}){
  const [data,setData]=useState(null),[outbox,setOutbox]=useState([]),[draft,setDraft]=useState({}),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [preview,setPreview]=useState(null);
  async function showPreview(invoiceId){setBusy(true);setError('');try{setPreview(await billingRequest(token,'/v1/platform/billing/invoices/'+encodeURIComponent(invoiceId)+'/fiscal-preview'));}catch(e){setError(e.message)}finally{setBusy(false)}}
  async function reload(){
    setError('');try{
      const [finance,emails]=await Promise.all([billingRequest(token,'/v1/platform/billing/finance'),billingRequest(token,'/v1/platform/billing/email-outbox')]);
      setData(finance);setOutbox(emails);
      setDraft(Object.fromEntries(finance.plans.map(p=>[p.key,{...p,price:String(p.price_minor/100),attach:''}])));
    }catch(e){setError(e.message)}
  }
  useEffect(()=>{reload();},[token]);
  async function mutate(path,method,body){setBusy(true);setError('');try{await billingRequest(token,path,method,body);await reload();}catch(e){setError(e.message)}finally{setBusy(false)}}
  const set=(key,field,value)=>setDraft(old=>({...old,[key]:{...old[key],[field]:value}}));
  const max=Math.max(1,...(data?.subscriptions||[]).map(x=>x.count));
  return <section className="panel pruvs-billing">
    <h2>Business subscription management</h2><p>Sandbox data. Merchant payments to Pruvs only; loyalty discount reconciliation is separate.</p>
    <button className="btn outline" onClick={reload}>Refresh</button>{error&&<p className="error-text" role="alert">{error}</p>}
    {data&&<>
      {data.schema_ready===false&&<p role="status" className="info-banner">Business billing database migration pending. Catalog is read-only.</p>}
      <h3>Recorded payment totals</h3><div className="pruvs-billing-usage">{data.paid_invoices_by_currency.map(x=><article key={x.currency}><strong>{money(x.amount_minor,x.currency)}</strong><p>{x.count} paid invoices</p></article>)}</div>
      {!data.paid_invoices_by_currency.length&&<p>No paid invoices recorded.</p>}
      <h3>Subscriptions by plan and status</h3>
      {data.subscriptions.map((x,i)=><div key={i} className="pruvs-billing-chart"><span>{x.plan||'Unassigned'} · {x.status}: {x.count}</span><progress max={max} value={x.count}/></div>)}
      {!data.subscriptions.length&&<p>No merchant subscriptions recorded.</p>}
      <h3>Provisional plan catalog</h3>
      {data.plans.map(p=>{const d=draft[p.key];if(!d)return null;return <details key={p.key}><summary>{p.name} · {money(p.price_minor,p.currency)} · {p.stripe_ready?'Price attached':'Unpublished'}</summary>
        <div className="pruvs-billing-usage">{['price','locations','staff','programs','ai_credits'].map(k=><label key={k}>{k.replaceAll('_',' ')}<input type="number" min="1" step={k==='price'?'.01':'1'} value={d[k]} onChange={e=>set(p.key,k,e.target.value)}/></label>)}</div>
        <label>Description<textarea value={d.description} onChange={e=>set(p.key,'description',e.target.value)}/></label>
        <button className="btn outline" disabled={busy||!data.schema_ready} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key,'PUT',{version:p.version,price:d.price,locations:d.locations,staff:d.staff,programs:d.programs,ai_credits:d.ai_credits,description:d.description})}>Save configuration</button>
        <button className="btn outline" disabled={busy||!data.schema_ready||!p.version} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key+'/publish','POST',{version:p.version})}>Publish to Stripe sandbox</button>
        <label>Sandbox Stripe Price ID <input value={d.attach} placeholder="price_..." onChange={e=>set(p.key,'attach',e.target.value)}/></label>
        <button className="btn outline" disabled={busy||!data.schema_ready||!d.attach||!p.version} onClick={()=>mutate('/v1/platform/billing/plans/'+p.key+'/attach-price','POST',{version:p.version,price_id:d.attach})}>Verify and attach</button>
      </details>})}
      <h3>Invoice reconciliation</h3><p>Stripe fee matching does not confirm bank payout or fiscal invoice submission.</p>
      <div className="pruvs-billing-table"><table><thead><tr>{['Merchant','Invoice','Gross','Stripe fee','Stripe net','Matching status','Fiscal status','Action'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{data.invoices.map(x=><tr key={x.invoice_id}><td>{x.merchant_id}</td><td>{x.invoice_id}</td><td>{money(x.amount_paid,x.currency)}</td><td>{money(x.stripe_fee_minor,x.settlement_currency||x.currency)}</td><td>{money(x.stripe_net_minor,x.settlement_currency||x.currency)}</td><td>{x.reconciliation_status}</td><td>{x.fiscal_status}</td><td><button className="btn outline" disabled={busy} onClick={()=>mutate('/v1/platform/billing/invoices/'+encodeURIComponent(x.invoice_id)+'/reconcile','POST',{})}>Match Stripe</button><button className="btn outline" disabled={busy} onClick={()=>showPreview(x.invoice_id)}>Fiscal data preview</button></td></tr>)}</tbody></table></div>
      {preview&&<section className="panel"><h3>Non-fiscal sandbox preview</h3><p>Stripe invoice: {preview.stripe_invoice_id}</p><p>Total: {money(preview.total_minor,preview.currency)}</p>{preview.blockers.map((b,i)=><p key={i}>{b}</p>)}<button className="btn outline" onClick={()=>setPreview(null)}>Close preview</button></section>}
      <h3>Email delivery</h3><div className="pruvs-billing-table"><table><thead><tr>{['Invoice','Recipient','State','Attempts','Action'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{outbox.map(x=><tr key={x.id}><td>{x.invoice_id}</td><td>{x.recipient_role}</td><td>{x.status}</td><td>{x.attempts}</td><td><button className="btn outline" disabled={busy||x.status==='sent'||x.attempts>=5} onClick={()=>mutate('/v1/platform/billing/email-outbox/'+encodeURIComponent(x.id)+'/retry','POST',{})}>Retry</button></td></tr>)}</tbody></table></div>
    </>}
  </section>;
}
