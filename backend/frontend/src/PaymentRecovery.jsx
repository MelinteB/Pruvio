import React from 'react';

export default function PaymentRecovery({result,busy,check,resume,ro}){
  const copy=(en,rom)=>ro?rom:en;
  const renewal=['invoice','authenticate'].includes(result?.state)&&result.url?result.renewal:null;
  const locale=ro?'ro-RO':'en-GB';
  const amount=renewal?.ron_minor;
  const retry=renewal?.retry_at;
  const messages={
    open:copy('Your existing checkout is still open.','Plata inițială este încă deschisă.'),
    authenticate:copy('Your bank needs you to confirm this payment on Stripe.','Banca îți cere să confirmi plata pe Stripe.'),
    invoice:copy('An existing invoice requires payment.','O factură existentă necesită plată.'),
    pending:copy('Waiting for Stripe confirmation. Check again before paying.','Așteptăm confirmarea Stripe. Verifică din nou înainte de a plăti.'),
    verified:copy('Payment verified. Your subscription has been refreshed.','Plată verificată. Abonamentul a fost actualizat.'),
    expired:copy('The previous checkout has expired.','Sesiunea de plată anterioară a expirat.'),
    none:copy('No unfinished checkout found.','Nu am găsit o plată nefinalizată.'),
    review:copy('Payment could not be confirmed. Contact support before paying again.','Plata nu a putut fi confirmată. Contactează echipa de asistență înainte de a plăti din nou.')
  };
  return <section className="psub-section">
    <div className="psub-row">
      <div className="psub-details">
        <strong>{renewal?copy('Subscription renewal','Reînnoirea abonamentului'):copy('Payment recovery','Recuperarea plății')}</strong>
        <small role="status">{messages[result?.state]||copy('Check a previous payment without starting another charge.','Verifică plata anterioară fără a iniția o nouă plată.')}</small>
        {Number.isSafeInteger(amount)&&amount>0&&<small>
          {copy('Amount remaining','Rest de plată')} · {new Intl.NumberFormat(locale,{minimumFractionDigits:2,maximumFractionDigits:2}).format(amount/100)} RON
        </small>}
        {Number.isSafeInteger(retry)&&retry*1000>Date.now()&&retry<8640000000000&&<small>
          {copy('Next automatic payment attempt','Următoarea încercare automată de plată')} · {new Date(retry*1000).toLocaleString(locale,{dateStyle:'medium',timeStyle:'short'})}
        </small>}
      </div>
      <button type="button" className="secondary" disabled={busy} onClick={check}>
        {copy('Check payment','Verifică plata')}
      </button>
    </div>
    {['open','invoice','authenticate'].includes(result?.state)&&result.url&&
      <button type="button" className="psub-stripe" disabled={busy} onClick={()=>resume(result.url)}>
        {result.state==='authenticate'?copy('Confirm with bank','Confirmă cu banca'):renewal?copy('Review renewal invoice','Vezi factura de reînnoire'):copy('Continue on Stripe','Continuă pe Stripe')}
      </button>}
  </section>;
}

