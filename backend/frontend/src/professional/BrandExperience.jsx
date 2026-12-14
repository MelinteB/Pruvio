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

export function HomeWelcome({ user }) {
  const firstName=(user?.name||user?.username||'').trim().split(/\s+/)[0]||'there';
  return <section className="pocket-home" aria-label={t('Pruvs Home')}>
    <h1>{t('Welcome back,')} <span>{firstName}.</span></h1>
    <Link to="/upload" className="scan-pass"><span><Camera size={26}/>{t('Scan a receipt')} <ArrowRight size={20}/></span><ScanArt/></Link>
    <div className="home-links">
      <Link to="/join"><Users size={19}/>{t('Join a shared bill')}</Link>
      <Link to="/history"><ReceiptText size={19}/>{t('Receipt library')}</Link>
    </div>
  </section>;
}

export function ProcessingStatus({ progress = 0, busy = false }) {
  if (!busy) return null;
  const uploading = progress < 100;
  return <div className="pruvs-processing" role="status" aria-live="polite">
    <ScanArt busy/><strong>{uploading ? t('Uploading securely') : t('Reading your receipt…')}</strong>
  </div>;
}

export const slogans = MESSAGES;
