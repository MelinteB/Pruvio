import './home-intro.css';
import { ScanArt } from '../Pocket';
import { t } from '../i18n';
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, BriefcaseBusiness, Camera, ChevronRight, ReceiptText, ScanLine, ShieldCheck, Sparkles, Users } from 'lucide-react';

const MESSAGES = Object.freeze([
  'Good moments. Fair shares.',
  'Every share matters.',
  'Less math. More moments.',
  'Shared fairly. Remembered simply.',
  'More than a bill.',
]);

export function BrandPhrase({ route = '/' }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    // Change between visits, but avoid transitions while reduced motion is preferred.
    setIndex(Math.floor(Math.random() * MESSAGES.length));
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return undefined;
    const id = window.setInterval(() => {
      if (!document.hidden) setIndex(current => (current + 1) % MESSAGES.length);
    }, 16000);
    return () => window.clearInterval(id);
  }, [route]);
  return <span className="pruvs-brand-phrase" aria-label={t("Pruvs brand message")}>{MESSAGES[index]}</span>;
}

// Match the existing single-column Home breakpoint. Never mount two copies
// of the authenticated activity or campaign feed.
const MOBILE_HOME_QUERY='(max-width: 760px)';
function useMobileHome(){
  const [mobile,setMobile]=useState(()=>typeof window!=='undefined'&&(window.matchMedia?.(MOBILE_HOME_QUERY)?.matches??window.innerWidth<=760));
  useEffect(()=>{
    const query=window.matchMedia?.(MOBILE_HOME_QUERY);
    const update=()=>setMobile(query?.matches??window.innerWidth<=760);
    if(query?.addEventListener)query.addEventListener('change',update);
    else if(query?.addListener)query.addListener(update);
    else window.addEventListener('resize',update);
    update();
    return()=>{if(query?.removeEventListener)query.removeEventListener('change',update);
      else if(query?.removeListener)query.removeListener(update);
      else window.removeEventListener('resize',update);};
  },[]);
  return mobile;
}

export function HomeWelcome({ user, children, activity }) {
  const mobile=useMobileHome();
  const split=Boolean(activity)&&mobile;
  const firstName=(user?.name||user?.username||'').trim().split(/\s+/)[0]||'there';
  return <div className={"home-overview-layout"+(split?" home-overview-mobile":"")}><section className="welcome-stage" aria-label={t('Pruvs Home')}>
    <div className="intro-shell">
      <div className="welcome-copy">
        <h1>{t('Welcome back,')} <span>{firstName}.</span></h1>
        <Link to="/upload" className="welcome-scan"><ScanLine size={24}/>{t('Scan a receipt')}<ArrowRight size={19}/></Link>
        <div className="welcome-shortcuts">
          <Link to="/join"><Users size={18}/>{t('Join a shared bill')}</Link>
          <Link to="/history"><ReceiptText size={18}/>{t('Receipt library')}</Link>
        </div>
      </div>
      <ScanArt/>
      {!split&&children}
    </div>
  </section>
  {activity}
  {split&&children&&<section className="welcome-stage home-campaign-after-activity"><div className="intro-shell home-campaign-shell">{children}</div></section>}
  </div>;
}

export function ProcessingStatus({ progress = 0, busy = false }) {
  if (!busy) return null;
  const uploading = progress < 100;
  return <div className="pruvs-processing" role="status" aria-live="polite">
    <ScanArt busy/><strong>{uploading ? t('Uploading securely') : t('Reading your receipt…')}</strong>
  </div>;
}

export const slogans = MESSAGES;
