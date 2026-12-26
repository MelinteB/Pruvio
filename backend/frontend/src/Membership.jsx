import PaymentRecovery from './PaymentRecovery';
import {Mark} from './Motion';
import { t, getLanguage } from './i18n';
import React, { useEffect, useState } from 'react';
import { useLocation, Link } from 'react-router-dom';
import { Check, ShieldCheck, CreditCard, ReceiptText, RefreshCw, Wallet, ScanLine, FileText } from 'lucide-react';
import { send, request } from './api';
import { useApp, Message } from './common';
import './subscription-workspace.css';

const ORDER=['free','plus','business'];
const planName=key=>({free:'Free',plus:'Plus',business:'Pro',pro:'Pro'}[key]||String(key||'Free'));
const resourceLabel=resource=>resource==='ocr'?t('AI receipt scans'):t('Expense reports');
function amount(minor,currency){return Number.isFinite(Number(minor))&&minor!=null?(Number(minor)/100).toFixed(2)+' '+String(currency||'').toUpperCase():'—'}
function dateLabel(value){if(!value)return '—';const date=new Date(value);return Number.isNaN(date.getTime())?'—':date.toLocaleDateString(getLanguage()==='ro'?'ro-RO':'en-GB');}
function safeStripeUrl(value){
  try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&(u.hostname==='stripe.com'||u.hostname.endsWith('.stripe.com'))?u.href:null;}catch{return null;}
}
function redirectToStripe(value){const url=safeStripeUrl(value);if(!url)throw new Error(t('Unexpected Stripe destination.'));if(typeof globalThis.pruvsStripe==='function')return globalThis.pruvsStripe(url);window.location.assign(url);}
function Meter({title,value,unit}){
  if(!value)return <div className="psub-meter"><strong>{title}</strong><small>{t('Loading usage…')}</small></div>;
  const pct=value.allowance>0?Math.max(0,Math.min(100,100*value.used/value.allowance)):100;
  return <div className="psub-meter"><div className="psub-row"><strong>{title}</strong><span>{value.used} / {value.allowance}</span></div><progress key={pct} aria-label={title} max="100" value={pct}/><small className="psub-muted">{value.remaining} {t('remaining')} · {value.extra_pc} {t("PC /")} {unit} {t('after allowance')}</small></div>;
}
function StripeStatus({billing,available,plans}){
  const pricesReady=['plus','business'].every(k=>plans?.[k]?.stripe_ready);
  return <div className="psub-notice" role="status"><ShieldCheck size={19}/><div>
    <strong>{billing.mode==='live'?t('Stripe payments'):t('Stripe sandbox')}</strong>
    <p>{!available?t('Checkout is not enabled. Your plan and usage remain available.'):!pricesReady?t('Stripe is enabled, but some subscription prices have not been published.'):billing.mode==='live'?t('Subscriptions are paid securely through Stripe.'):t('Test checkout is enabled. No real money is charged.')}</p>
  </div></div>;
}

function ChangeQuote({quote,current,target,language,busy,onConfirm,onCancel}){
  const copy=(en,ro)=>language==='ro'?ro:en;
  const money=n=>amount(n,quote.currency);
  const due=money(quote.due_minor);
  const date=dateLabel(quote.renewal_at*1000);
  return <section className="psub-section" aria-live="polite">
    <strong>{current} → {target}</strong>
    {quote.downgrade?<p>{copy('Keep your current plan until','Păstrezi planul actual până la')} {date}.</p>:<>
      <div className="psub-row"><span>{copy('Unused credit','Credit neutilizat')} · {current}</span><strong>{money(quote.credit_minor)}</strong></div>
      <div className="psub-row"><span>{target} · {copy('remaining period','perioada rămasă')}</span><strong>{money(quote.charge_minor)}</strong></div>
      {!!quote.adjustment_minor&&<div className="psub-row"><span>{copy('Stripe adjustments','Ajustări Stripe')}</span><strong>{money(quote.adjustment_minor)}</strong></div>}
    </>}
    <div className="psub-row"><strong>{copy('Due today','De plată azi')}</strong><strong>{due}</strong></div>
    <p>{copy('Next renewal','Următoarea reînnoire')} · {date} · {money(quote.renewal_minor)}</p>
    <button className="psub-stripe" type="button" disabled={busy} onClick={onConfirm}>{quote.downgrade?
      copy('Schedule downgrade','Programează trecerea la planul inferior'):quote.due_minor?
      copy('Upgrade and pay ','Actualizează și plătește ')+due:copy('Confirm upgrade','Confirmă actualizarea')}</button>
    <button className="secondary" type="button" disabled={busy} onClick={onCancel}>{copy('Back','Înapoi')}</button>
  </section>;
}

export default function Membership(){
  const {user}=useApp();
  return <AccountMembership key={user?.id ?? 'guest'}/>;
}

function AccountMembership(){
  const {membership,refreshMembership,user}=useApp();
  const location=useLocation();
  const params=new URLSearchParams(location.search);
  const stripeResult=params.get('stripe');
  const exhausted=params.get('limit');
  const [tab,setTab]=useState(stripeResult&&stripeResult!=='cancelled'?'billing':'plans');
  const [saving,setSaving]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
  const [invoices,setInvoices]=useState(null),[check,setCheck]=useState(null);
  const billing=membership?.billing||{},plans=membership?.plans||{};
  const plan=membership?.plan==='pro'?'business':membership?.plan||'free';
  const language=getLanguage();
  const displayName=key=>(language==='ro'?plans[key]?.name_ro:plans[key]?.name)||planName(key);
  const current=plans[plan];
  const copy=(en,ro)=>language==='ro'?ro:en;
  const lock=React.useRef(false);
  const [recovery,setRecovery]=useState(null);
  const [interrupted,setInterrupted]=useState(false);
  const [quote,setQuote]=useState(null), [waiting,setWaiting]=useState(null);
  const period=membership?.allowance_period;
  useEffect(()=>{setRecovery(null);setInterrupted(false);setQuote(null);setWaiting(null);},[user?.id]);
  useEffect(()=>{
    if(!quote)return;
    const timeout=setTimeout(()=>{setQuote(null);setNotice(copy('Price expired. Review it again.','Prețul a expirat. Verifică-l din nou.'));},Math.max(0,quote.expires_at*1000-Date.now()));
    return ()=>clearTimeout(timeout);
  },[quote]);
  const available=membership?.payment_available===true;
  const isPaying=billing.has_subscription&&!['canceled','incomplete_expired','none'].includes(billing.status);
  useEffect(()=>{refreshMembership?.();},[user?.id]);
  useEffect(()=>{if(stripeResult)setTab(stripeResult==='cancelled'?'plans':'billing');},[stripeResult]);
  useEffect(()=>{
    if(!available||!(waiting||billing.pending_change&&!billing.scheduled_downgrade||
      (stripeResult==='success'&&!isPaying)||(stripeResult==='changed'&&plan!=='business')))return;
    if(waiting&&plan===waiting&&billing.status==='active'&&!billing.pending_change){
      setWaiting(null);
      setNotice(displayName(plan)+copy(' is active.',' este activ.'));
      return;
    }
    let stopped=false,timer,attempt=0;
    async function poll(){
      await refreshMembership?.();
      if(!stopped&&++attempt<6)timer=setTimeout(poll,Math.min(8000,1500*(attempt+1)));
    }
    timer=setTimeout(poll,1500);
    return ()=>{stopped=true;clearTimeout(timer);};
  },[available,waiting,plan,billing.status,!!billing.pending_change,!!billing.scheduled_downgrade,stripeResult,isPaying,refreshMembership]);
  async function run(action){
    if(lock.current)return;
    lock.current=true;
    setSaving(true);setNotice('');setError('');
    try{await action();}catch(e){setError(t(e.message||'Could not complete the request.'));}finally{lock.current=false;setSaving(false);}
  }
  function refresh(){return run(async()=>{await refreshMembership?.();setNotice(t('Subscription status refreshed.'));});}
  const mounted=React.useRef(false);
  useEffect(()=>{
    mounted.current=true;
    return ()=>{mounted.current=false;};
  },[]);
  const returned=['success','changed'].includes(stripeResult);
  const verification=billing.verification_status;
  const automatic=available&&!!user?.id&&(returned||!!billing.pending_invoice_url||
    verification==='reconcile'||verification==='payment_required');
  const checkedReturn=React.useRef(null);
  useEffect(()=>{
    if(!automatic){checkedReturn.current=null;return;}
    if(checkedReturn.current===location.key)return;
    const timer=setTimeout(()=>{
      if(lock.current||checkedReturn.current===location.key)return;
      checkedReturn.current=location.key;
      recover();
    },350);
    return ()=>clearTimeout(timer);
  },[automatic,location.key]);
  const retries=React.useRef(0);
  useEffect(()=>{
    if(!available||saving||recovery?.state!=='pending'||retries.current>=3)return;
    const timer=setTimeout(()=>{
      retries.current+=1;
      recover(true);
    },2000*2**retries.current);
    return ()=>clearTimeout(timer);
  },[available,recovery,saving]);
  function recover(retry=false){
    return run(async()=>{
      setQuote(null);
      if(retry!==true)retries.current=0;
      checkedReturn.current=location.key;
      setRecovery({state:'pending'});
      let result;
      try{result=await send('/commerce/billing/recover');}
      catch(e){setRecovery({state:'review'});throw e;}
      if(!mounted.current)return;
      const url=safeStripeUrl(result?.url);
      const host=result?.state==='open'?'checkout.stripe.com':'invoice.stripe.com';
      setRecovery({state:result?.state||'review',renewal:result?.renewal,url:url&&new URL(url).host===host?url:null});
      setInterrupted(true);
      await refreshMembership?.();
    });
  }
  function startCheckout(key){
    return run(async()=>{
      setQuote(null);
      setRecovery(null);
      let result;
      try{result=await send('/commerce/billing/'+(isPaying?'change-plan':'checkout'),{plan:key,language});}
      catch(e){setInterrupted(true);throw e;}
      if(!isPaying){await redirectToStripe(result.checkout_url||result.url);return;}
      if(result.preview?.plan!==key||!result.preview.quote_id)throw Error(copy('Refresh to review the price.','Reîncarcă pentru a verifica prețul.'));
      setQuote(result.preview);
    });
  }
  function confirmChange(){
    return run(async()=>{
      const payload={plan:quote.plan,quote_id:quote.quote_id,confirm:true,confirm_downgrade:quote.downgrade,language};
      try{
        const result=await send('/commerce/billing/change-plan',payload);
        setQuote(null);
        if(result.scheduled)setNotice(t('Downgrade scheduled for the end of the paid period.'));
        else{
          setWaiting(quote.plan);
          setNotice(copy('Checking payment with Stripe…','Verificăm plata cu Stripe…'));
          if(result.url){await redirectToStripe(result.url);return;}
        }
      }catch(e){
        setInterrupted(true);setQuote(null);
        throw e;
      }finally{await refreshMembership?.();}
    });
  }
  function billingAction(path,confirmMessage){
    if(confirmMessage&&!window.confirm(confirmMessage))return;
    return run(async()=>{
      const r=await send('/commerce/billing/'+path,{language});
      if(r.url){await redirectToStripe(r.url);return;}
      await refreshMembership?.();
      setNotice(path==='cancel'?t('Cancellation scheduled for the end of your paid period.'):t('Subscription renewal resumed.'));
    });
  }
  function loadInvoices(){return run(async()=>{setInvoices(await request('/commerce/billing/invoices'));});}
  function requestPlan(key){return run(async()=>{
    const response=await send('/commerce/upgrade-request',{plan:key});
    setNotice(response.message||t('Upgrade requested.'));await refreshMembership?.();
  });}
  function reconcile(){return run(async()=>{
    const response=await send('/commerce/referrals/reconcile');
    setNotice(response.newly_rewarded?t('Referral rewards updated.'):t('No further pending referrals meet the saved-item and verification requirements.'));
    await refreshMembership?.();
  });}
  function checkStripe(){return run(async()=>{setCheck(await request('/commerce/billing/admin/readiness'));});}

  return <section id="membership" className="psub" aria-label={t('Subscription & billing')}>
    <header className="psub-hero">
      <div className="membership-heading"><span className="cutout ticket" aria-hidden="true"/><h2>{t('Subscription & billing')}</h2></div>
      <div className="psub-hero-plan"><span className="psub-eyebrow">{t('Your current plan')}</span><strong>{displayName(plan)}</strong><small>{membership?.source==='administrator'?t('Assigned by administration'):membership?.source==='stripe'?t('Paid through Stripe'):t('Free membership')}</small></div>
    </header>
    <nav className="psub-tabs" aria-label={t('Billing workspace')}>
      {[['plans',t('Subscriptions')],['billing',t('Payments & invoices')],['credits',t('Pruvs Credits')]].map(([key,title])=><button type="button" key={key} aria-pressed={tab===key} onClick={()=>setTab(key)}>{title}</button>)}
    </nav>
    {exhausted&&<Message error={t('Your monthly allowance has been reached.')+' '+resourceLabel(exhausted)}/>}
    {error&&<Message error={error}/>}
    {notice&&<Message>{notice}</Message>}
    {available&&(tab==='billing'||interrupted||stripeResult||automatic)&&<PaymentRecovery ro={language==='ro'} busy={saving}
      result={recovery} check={recover} resume={url=>run(()=>redirectToStripe(url))}/>}
    {!recovery&&stripeResult==='success'&&!isPaying&&<Message>{t('Checkout returned to Pruvs. Your plan activates after verified Stripe payment. Refresh to check your subscription status.')}</Message>}
    {!recovery&&stripeResult==='changed'&&plan!=='business'&&<Message>{t('Upgrade submitted to Stripe. The higher plan becomes active as soon as payment is verified, not at renewal. Refresh to confirm the active plan.')}</Message>}
    {!recovery&&stripeResult==='cancelled'&&<Message>{copy('You left checkout. Choose the same plan to resume or another plan to replace the unpaid checkout.','Ai ieșit din pagina de plată. Alege același plan pentru a continua sau alt plan pentru a înlocui sesiunea de plată nefinalizată.')}</Message>}

    {tab==='plans'&&isPaying&&available&&billing.cancel_at_period_end&&<section className="psub-section">
      <p>{copy('Renewal is off. Resume before changing plans.','Reînnoirea este oprită. Reia abonamentul înainte de schimbarea planului.')}</p>
      <button type="button" className="secondary" disabled={saving} onClick={()=>billingAction('resume',t('Resume automatic renewal?'))}>{t('Resume subscription')}</button>
    </section>}
    {billing.scheduled_downgrade&&<section className="psub-section"><strong>{t('Scheduled downgrade')}: {displayName(billing.scheduled_downgrade.plan)} · {dateLabel(billing.scheduled_downgrade.effective_at)}</strong><p>{t('Your current plan remains active until the paid period ends.')}</p><button className="secondary" disabled={saving} onClick={()=>{if(window.confirm(t('Cancel the scheduled downgrade?')))run(async()=>{await send('/commerce/billing/cancel-downgrade',{});await refreshMembership?.();setNotice(t('Scheduled downgrade cancelled.'));})}}>{t('Cancel scheduled downgrade')}</button></section>}
    {isPaying&&billing.status==='active'&&<p className="psub-muted">{t('Current plan benefits are available now, during the paid period.')}</p>}
    {tab==='plans'&&<>
      <p className="psub-muted">{t('Upgrades take effect after the prorated payment is verified. The full new recurring price applies at the next renewal. Only downgrades are scheduled for the end of the paid period.')}</p>
      <section className="psub-section"><div className="psub-row"><div><h3>{t('Monthly usage')}</h3><p className="psub-muted">{period?dateLabel(period.start)+' – '+dateLabel(period.end):membership?.month||'—'}</p></div><button type="button" className="secondary psub-secondary-action" onClick={refresh} disabled={saving}><RefreshCw size={15}/>{t('Refresh')}</button></div>
        <div className="psub-meters"><Meter title={t('AI receipt scans')} value={membership?.usage?.ocr} unit={t('scan')}/><Meter title={t('Expense reports')} value={membership?.usage?.expense_report} unit={t('report')}/></div>
        <p className="psub-muted">{period&&copy('Allowance resets on ','Limita se reînnoiește la ')+dateLabel(period.end)}</p>
      </section>
      <div className="psub-row"><div><h3>{t('Compare plans')}</h3></div><span className="psub-tag">{t('Secure checkout with Stripe')}</span></div>
      <StripeStatus billing={billing} available={available} plans={plans}/>
      <div className="psub-plans">{ORDER.map(key=>{
        const item=plans[key],paid=key!=='free',active=plan===key&&(!paid||isPaying);
        const changeAllowed=isPaying&&billing.can_change_plan===true;
        const disabled=saving||active||(paid&&(['pending','invoice','authenticate','review'].includes(recovery?.state)||(!recovery&&automatic)))||(!paid?(!isPaying||billing.pending_change||billing.cancel_at_period_end||!available):(!available||!item?.stripe_ready||(isPaying&&!changeAllowed)));
        const reason=active?t('Current plan'):!paid?(isPaying?t('Paid benefits remain until the end of the current billing period.'):t('Included with every account')):!available?t('Stripe checkout is disabled'):!item?.stripe_ready?t('Stripe price not published'):isPaying&&!changeAllowed?(billing.pending_change||billing.cancel_at_period_end?t('Resolve the existing subscription change or cancellation first.'):verification==='unavailable'?copy('Stripe is temporarily unavailable.','Stripe este temporar indisponibil.'):
          verification==='payment_required'?copy('An invoice needs attention.','O factură necesită atenție.'):
          verification==='reconcile'&&!recovery?copy('Checking your subscription…','Verificăm abonamentul…'):
          verification==='restricted'?copy('Plan changes are currently unavailable.','Schimbarea planului nu este disponibilă momentan.'):
          copy('Subscription verification is incomplete.','Verificarea abonamentului este incompletă.')):'';
        return <article className="psub-plan" key={key} data-plan={key} data-current={active}>
          <div className="psub-plan-heading"><h3>{displayName(key)}</h3>{active&&<span className="psub-current">{t('Current plan')}</span>}</div>
          <div className="psub-price">{item?.price_display||'—'} <small>/ {item?.interval_count>1?item.interval_count+' ':''}{t(item?.interval||'month')}</small></div>
          <p className="psub-muted">{(language==='ro'?item?.description_ro:item?.description)||t('Plan description not configured for this language.')}</p>
          <div className="psub-quota-grid"><div className="psub-quota"><ScanLine size={17}/><strong>{item?.ocr_allowance??'—'}</strong><small>{t('Receipts / month')}</small></div><div className="psub-quota"><FileText size={17}/><strong>{item?.expense_reports??'—'}</strong><small>{t('Reports / month')}</small></div></div>
          <ul className="psub-features">
            <li><Check size={15}/><span>{paid
              ?copy('Edit saved expense reports without using another report credit','Editezi deconturile salvate fără să consumi încă un raport din plan')
              :copy('View and download saved expense reports. Editing requires Plus or Pro.','Poți vizualiza și descărca deconturile salvate. Editarea necesită Plus sau Pro.')}</span></li>
            <li><Check size={15}/><span>{key==='free'?t('Device-only receipt storage'):t('Private cloud backup and local copies')}</span></li>{((language==='ro'?item?.features_ro:item?.features)||[]).map((feature,i)=><li key={i}><Check size={15}/><span>{t(feature)}</span></li>)}</ul>
          {quote?.plan===key&&available&&changeAllowed?<ChangeQuote quote={quote} current={displayName(plan)}
            target={displayName(key)} language={language} busy={saving} onConfirm={confirmChange} onCancel={()=>setQuote(null)}/>:
          <div className="psub-actions"><button type="button" className={paid&&!active?'psub-stripe':'secondary'} disabled={disabled} onClick={()=>paid?startCheckout(key):billingAction('cancel',t('Cancel renewal at the end of the current paid period? You will keep paid benefits until then.'))}>{active?t('Current plan'):!paid?(isPaying?t('Switch to Free at renewal'):t('Included')):isPaying&&plan==='business'&&key==='plus'?copy('Review downgrade','Verifică schimbarea'):isPaying&&plan==='plus'&&key==='business'?copy('Review upgrade','Verifică actualizarea'):isPaying?t('Review plan change'):t('Subscribe with Stripe')}</button>
            {reason&&<small className="psub-muted">{reason}</small>}
            {paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)&&<button type="button" className="secondary psub-secondary-action" disabled={saving||membership?.upgrade_request?.plan===key} onClick={()=>requestPlan(key)}>{membership?.upgrade_request?.plan===key?t('Upgrade request pending'):t('Request admin upgrade')}</button>}
          </div>}
        </article>;
      })}</div>
      <section className="psub-section"><div className="psub-row"><div className="psub-details"><ShieldCheck size={22}/><div><strong>{t('Payments secured by Stripe')}</strong><small className="psub-muted">{t('Card information is entered on Stripe Checkout, not stored by Pruvs. Your subscription changes only after payment confirmation.')}</small></div></div><button className="secondary" type="button" onClick={()=>setTab('billing')}>{t('Manage billing')}</button></div></section>
    </>}
    {tab==='billing'&&<>
      <StripeStatus billing={billing} available={available} plans={plans}/>
      <section className="psub-section">
        <div className="psub-row"><div><h3>{t('Subscription status')}</h3><p className="psub-muted">{t('Payment provider')}{t(": Stripe")}</p></div><button type="button" className="secondary psub-secondary-action" disabled={saving} onClick={refresh}><RefreshCw size={15}/>{t('Refresh')}</button></div>
        <div className="psub-facts"><div className="psub-fact"><small>{t('Plan')}</small><strong>{planName(plan)}</strong></div><div className="psub-fact"><small>{t('Billing price')}</small><strong>{isPaying?(billing.current_price?amount(billing.current_price.price_minor,billing.current_price.currency)+' / '+(billing.current_price.interval_count>1?billing.current_price.interval_count+' ':'')+t(billing.current_price.interval):'—'):current?.price_display||'—'}</strong></div><div className="psub-fact"><small>{t('Stripe status')}</small><strong>{t(billing.status||'none')}</strong></div><div className="psub-fact"><small>{t(billing.cancel_at_period_end?'Paid period ends':'Next billing renewal')}</small><strong>{dateLabel(billing.period_end)}</strong></div></div>
        {billing.pending_change&&<p className="psub-muted">{t('A subscription change is pending. Refresh after Stripe confirmation.')}</p>}
        {billing.cancel_at_period_end&&<p className="psub-muted">{t('Automatic renewal is scheduled to stop at the end of the current paid period.')}</p>}
        <div className="row wrap">
          {isPaying&&billing.cancel_at_period_end?<button type="button" className="secondary" disabled={saving||!available} onClick={()=>billingAction('resume',t('Resume automatic renewal?'))}>{t('Resume subscription')}</button>:isPaying?<button type="button" className="secondary" disabled={saving||!available} onClick={()=>billingAction('cancel',t('Cancel renewal at the end of the current paid period? You will keep paid benefits until then.'))}>{t('Cancel subscription')}</button>:<button type="button" className="secondary" onClick={()=>setTab('plans')}>{t('Compare plans')}</button>}
        </div>
      </section>
      <section className="psub-section">
        <h3>{t('Payment methods')}</h3>
        <div className="psub-billrow"><div className="psub-details"><CreditCard size={23}/><div><strong>{t('Stripe Customer Portal')}</strong><small className="psub-muted">{billing.has_customer?t('Update your payment method and billing address securely through Stripe.'):t('A billing customer is created when you start a paid subscription.')}</small></div></div><button type="button" className="psub-stripe" disabled={saving||!billing.has_customer||!available} onClick={()=>billingAction('portal')}>{t('Manage payment details')}</button></div>
      </section>
      <section className="psub-section"><div className="psub-row"><div><h3>{t('Invoices & payment history')}</h3><p className="psub-muted">{t('Stripe payment invoices and downloadable PDFs. Fiscal invoicing is not yet available.')}</p></div><button className="secondary" type="button" disabled={saving||!billing.has_customer||!available} onClick={loadInvoices}><ReceiptText size={16}/>{t('Load invoices')}</button></div>
        {!billing.has_customer?<p className="psub-muted">{t('No paid subscription or billing history yet.')}</p>:invoices===null?<p className="psub-muted">{t('Load invoices to view your Stripe payment history.')}</p>:!invoices.length?<p className="psub-muted">{t('No invoices found.')}</p>:invoices.map(inv=><div className="psub-billrow" key={inv.id}><div className="psub-details"><ReceiptText size={20}/><div><strong>{amount(inv.total_minor,inv.currency)}</strong><small className="psub-muted">{dateLabel(inv.created)} · {t(inv.status)}</small></div></div><div className="psub-invoice-actions">{safeStripeUrl(inv.invoice_url)&&<a className="secondary" href={safeStripeUrl(inv.invoice_url)} target="_blank" rel="noopener noreferrer">{t('View invoice')}</a>}{safeStripeUrl(inv.pdf_url)&&<a className="secondary" href={safeStripeUrl(inv.pdf_url)} target="_blank" rel="noopener noreferrer">{t('Download PDF')}</a>}</div></div>)}
      </section>
      {user?.is_admin&&<section className="psub-section psub-admin"><div className="psub-row"><div><span className="psub-eyebrow psub-muted">{t('Administrator only')}</span><h3>{t('Stripe setup')}</h3></div><span className="psub-tag">{billing.mode==='live'?'LIVE':'SANDBOX'}</span></div>
        <p className="psub-muted">{t('Check server credentials and payment availability without exposing API keys. Publish or attach subscription prices in Admin.')}</p>
        <div className="psub-facts">{['plus','business'].map(key=><div key={key} className="psub-fact"><small>{displayName(key)}</small><strong>{plans[key]?.stripe_ready?t('Price attached'):t('Price not published')}</strong></div>)}</div>
        <div className="row wrap"><button type="button" className="secondary" disabled={saving} onClick={checkStripe}>{t('Check Stripe configuration')}</button><Link className="secondary" to="/admin">{t('Open Admin dashboard')}</Link></div>
        {check&&<div className="psub-facts" role="status">{[[t('API connection'),check.api_connected],[t('Stripe mode verified'),check.mode_verified],[t('Webhook secret configured'),check.webhook_secret_present],[t('Checkout enabled'),check.payments_enabled&&check.catalog_verified],[t('Core portal verified'),check.portal_verified],[t('Catalog verified'),check.catalog_verified],[t('Invoice sender configured'),check.email_sender_configured],[t('Owner copy configured'),check.owner_copy_configured]].map(([name,value])=><div className="psub-fact" key={name}><small>{name}</small><strong>{value?t('Yes'):t('No')}</strong></div>)}{check.catalog_diagnostic&&<p>{t('Catalog diagnostic')}: {t(check.catalog_diagnostic)}</p>}{check.message&&<p className="psub-error">{t(check.message)}</p>}</div>}
      </section>}
    </>}
    {tab==='credits'&&<section className="psub-section">
      <div className="psub-row"><div><span className="psub-eyebrow psub-muted">{t('Promotional credits')}</span><h3>{t('Pruvs Credits')}</h3></div><Wallet size={25}/></div>
      <div className="psub-facts"><div className="psub-fact"><small>{t('Available balance')}</small><span className="psub-credits-total">{membership?.credits??'—'} {t("PC")}</span></div><div className="psub-fact"><small>{t('Bonus AI scans available')}</small><span className="psub-credits-total">{membership?.bonus_ocr_remaining??0}</span></div></div>
      <p>{t('Qualifying referrals earn')} {membership?.reward_policy?.pc_reward??5} {t("PC +")} {membership?.reward_policy?.ocr_bonus??2} {t('AI OCR scans.')}</p>
      <h3>{t('Use your credits')}</h3><p><strong>{membership?.pc_costs?.ocr??2} {t("PC")}</strong> {t('= one additional AI OCR scan;')} <strong>{membership?.pc_costs?.expense_report??5} {t("PC")}</strong> {t('= one additional expense report after your monthly allowance runs out.')}</p>
      <p className="psub-muted">{t('Credits are spent only with your explicit consent on Scan or Create expense report. They are not cash or merchant loyalty points, and cannot be transferred or exchanged for vouchers.')}</p>
      <div className="row wrap"><Link className="secondary" to="/upload">{t('Scan a receipt')}</Link><Link className="secondary" to="/expenses/new">{t('Create expense report')}</Link></div>
      <h3>{t('Referrals and credit history')}</h3><p>{membership?.referrals?.rewarded??0} {t('qualified')} · {membership?.referrals?.pending??0} {t('pending')}</p>
      <button type="button" className="secondary" disabled={saving} onClick={reconcile}>{t('Recheck pending referrals')}</button>
      {!!membership?.credit_entries?.length&&<details><summary>{t('Credit history')}</summary><ul>{membership.credit_entries.map((e,i)=><li key={i}>{e.delta>0?'+':''}{e.delta} {t("PC ·")} {e.reason.replaceAll('_',' ')} · {e.at?.slice(0,10)}</li>)}</ul></details>}
    </section>}
  </section>;
}

