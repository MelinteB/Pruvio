import GlassRibbon from '../GlassRibbon';
import {Mark} from '../Motion';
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

export function HomeWelcome({ user, children, activity, activeBill, firstVisit }) {
  function showActivity(){
    const target=document.getElementById('home-activity');
    if(!target)return;
    target.focus({preventScroll:true});
    target.scrollIntoView?.({block:'start',behavior:window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches?'auto':'smooth'});
  }
  const firstName=(user?.name||user?.username||'').trim().split(/\s+/)[0]||t('there');
  return <div className="home-overview-layout"><section className="welcome-stage home-dashboard-v2" aria-label={t('Pruvs Home')}>
    <div className="intro-shell paper-arrival">
      <div className="welcome-copy">
        <div className="greeting"><h1>{t(firstVisit?'Welcome,':'Welcome back,')} <span>{firstName}.</span></h1>
        <Link className="paper-camera" to="/upload" aria-label={t("Scan a receipt")}><span className="cutout camera" aria-hidden="true"/></Link>
        <Link className="paper-camera paper-live" to="/live" aria-label="Pruvs Live"><span className="cutout camera live-cutout" aria-hidden="true"/></Link>
        </div>
        <div className="welcome-campaign-slot">{children}</div>
        <Link to="/upload" className="welcome-scan"><ScanLine size={24}/>{t("Scan a receipt")}</Link>
        <div className="welcome-shortcuts">
          <Link to="/join"><Users size={18}/>{t('Join a shared bill')}</Link>
          <Link to="/history"><ReceiptText size={18}/>{t('History')}</Link>
        </div>
        {activeBill?<Link className="resume-bill" to={'/bill/'+encodeURIComponent(activeBill.token)}><Mark kind="bills" small/><span>{t('Continue split')} · {activeBill.source_name||t('Shared bill')}</span><ChevronRight size={17}/></Link>:activity&&<button type="button" className="welcome-activity-shortcut" aria-controls="home-activity" onClick={showActivity}><ReceiptText size={17}/>{t("Recent activity")}<ChevronRight size={17}/></button>}
      </div>
    </div>
  </section>
  {activity}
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
