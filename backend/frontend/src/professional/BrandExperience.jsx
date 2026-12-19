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
  const firstName=(user?.name||user?.username||'').trim().split(/\s+/)[0]||t('there');
  return <div className="home-overview-layout"><section className="welcome-stage home-dashboard-v2" aria-label={t('Pruvs Home')}>
    <div className="intro-shell">
      <div className="welcome-copy">
        <div className="greeting"><h1>{t(firstVisit?'Welcome,':'Welcome back,')} <span>{firstName}.</span></h1><GlassRibbon/></div>
        <div className="home-actions">
          {activeBill&&<Link className="home-primary" to={'/bill/'+encodeURIComponent(activeBill.token)}>
            <Users size={20}/><span>{t('Continue split')} · {activeBill.source_name||t('Shared bill')}</span><ChevronRight size={17}/>
          </Link>}
          <Link className={activeBill?'home-secondary':'home-primary'} to="/upload"><ScanLine size={20}/>{t('Scan a receipt')}</Link>
          <Link className="home-secondary" to="/join"><Users size={19}/>{t('Join a shared bill')}</Link>
        </div>
        {activity}
      </div>
      {children&&<div className="welcome-campaign-slot">{children}</div>}
    </div>
  </section>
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
