import React from 'react';

export default function PaymentRecovery({result,busy,check,resume,ro}){
  const copy=(en,rom)=>ro?rom:en;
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
        <strong>{copy('Payment recovery','Recuperarea plății')}</strong>
        <small role="status">{messages[result?.state]||copy('Check a previous payment without starting another charge.','Verifică plata anterioară fără a iniția o nouă plată.')}</small>
      </div>
      <button type="button" className="secondary" disabled={busy} onClick={check}>
        {copy('Check payment','Verifică plata')}
      </button>
    </div>
    {['open','invoice','authenticate'].includes(result?.state)&&result.url&&
      <button type="button" className="psub-stripe" disabled={busy} onClick={()=>resume(result.url)}>
        {result.state==='authenticate'?copy('Confirm with bank','Confirmă cu banca'):copy('Continue on Stripe','Continuă pe Stripe')}
      </button>}
  </section>;
}

