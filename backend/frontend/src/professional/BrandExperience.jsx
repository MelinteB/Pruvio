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
  const journeys=[
    {to:'/upload',label:'Scan a receipt',detail:'Start a fresh split',Icon:ScanLine,theme:'scan',tag:'START HERE'},
    {to:'/join',label:'Join a bill',detail:'Use your invitation',Icon:Users,theme:'join',tag:'SHARE'},
    {to:'/bills',label:'Your shared bills',detail:'Review open and settled',Icon:ReceiptText,theme:'bills',tag:'MANAGE'},
    {to:'/history',label:'Receipt library',detail:'Find what you saved',Icon:BriefcaseBusiness,theme:'history',tag:'ORGANIZE'},
  ];
  return <section className="core-home-dashboard core-v7160-dashboard" aria-label={t("Pruvs Home")}>
    <div className="core-v7160-hero">
      <div className="core-v7160-hero-copy">
        <h1>{t("Welcome back,")} <span>{firstName}.</span></h1>
        <p>{t("Scan, split and keep track of shared bills in one place.")}</p>
        <div className="core-v7160-hero-actions">
          <Link to="/upload" className="core-v7160-hero-primary"><Camera size={19}/> {t("Scan a receipt")} <ArrowRight size={18}/></Link>
          <Link to="/join" className="core-v7160-hero-secondary"><Users size={18}/> {t("Join a shared bill")}</Link>
        </div>
        <div className="core-v7160-hero-proof"><ShieldCheck size={16}/> {t("You review every amount. Pruvs doesn't move money.")}</div>
      </div>
      <div className="core-v7160-visual" aria-hidden="true">
        <div className="core-v7160-visual-glow"/>
        <div className="core-v7160-receipt-demo">
          <div className="core-v7160-demo-head"><span className="core-v7160-demo-symbol"><ReceiptText size={20}/></span><div><b>{t("Shared dinner")}</b><small>{t("ILLUSTRATIVE EXAMPLE")}</small></div><span className="core-v7160-demo-dot"/></div>
          <div className="core-v7160-demo-total"><small>{t("Example bill total")}</small><strong>184.50 <em>{t("RON")}</em></strong></div>
          <div className="core-v7160-demo-lines"><span><i/>{t("Pizza & drinks")}<b>108.00</b></span><span><i/>{t("Shared appetizers")}<b>76.50</b></span></div>
          <div className="core-v7160-demo-share"><div><span className="core-v7160-avatar a">{t("A")}</span><span className="core-v7160-avatar b">{t("B")}</span><span className="core-v7160-avatar c">{t("C")}</span></div><strong>{t("One bill. Clear shares.")}</strong></div>
          <div className="core-v7160-demo-cta">{t("Review everyone's share")} <ArrowUpRight size={15}/></div>
        </div>
      </div>
    </div>
    <div className="core-v7160-section-title"><div><span className="core-v7160-kicker">{t("WHAT WOULD YOU LIKE TO DO?")}</span><h2>{t("Your next move, made simple.")}</h2></div><Link to="/history">{t("View everything")} <ChevronRight size={17}/></Link></div>
    <div className="core-v7160-journeys">{journeys.map(({to,label,detail,Icon,theme,tag})=>
      <Link key={to} className={'core-v7160-journey is-'+theme} to={to}>
        <div className="core-v7160-journey-top"><span className="core-v7160-journey-icon"><Icon size={23}/></span><ArrowUpRight size={18}/></div>
        <small>{tag}</small><h3>{label}</h3><p>{detail}</p>
        <span className="core-v7160-journey-bar"/>
      </Link>
    )}</div>
  </section>;
}

export function ProcessingStatus({ progress = 0, busy = false }) {
  if (!busy) return null;
  const uploading = progress < 100;
  return <div className="pruvs-processing" role="status" aria-live="polite">
    <span className="pruvs-progress-pulse" aria-hidden="true" />
    <div><strong>{uploading ? 'Uploading securely' : 'Processing your receipt'}</strong>
      <small>{uploading ? `File transfer ${Math.max(0, Math.min(100, Number(progress) || 0))}%` : 'AI extraction can take a moment. Review the result before splitting.'}</small>
    </div>
  </div>;
}

export const slogans = MESSAGES;
