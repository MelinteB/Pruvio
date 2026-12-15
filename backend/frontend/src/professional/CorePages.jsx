import { t } from '../i18n';
import {participantColors, participantStyle} from '../participant-colors';
import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Camera, Check, CheckCircle2, CircleHelp, ClipboardList, CreditCard, FileCheck2, FileText, ImagePlus, Link2, LockKeyhole, ReceiptText, ScanLine, ShieldCheck, Sparkles, Users, Wallet, X, MessageCircle } from 'lucide-react';
import { money } from '../api';
import {Message} from '../common';

/** Public introduction; the original logo remains a server-hosted brand asset. */
export function Welcome() {
  return <div className="core-public">
    <div className="core-public-hero">
      <div className="core-public-copy">
        <h1>{t("Good moments.")}<br /><span>{t("Fair shares.")}</span></h1>
        <p>{t("Scan a receipt. Choose your items. See everyone’s share.")}</p>
        <div className="core-public-cta">
          <Link to="/register" className="primary">{t("Get started")} <ArrowRight size={17}/></Link>
          <Link to="/login" className="secondary">{t("Sign in")}</Link>
        </div>
        <div className="core-trust-note"><ShieldCheck size={17}/> {t("You review every amount before sharing. Pruvs does not move money.")}</div>
      </div>
      <div className="core-public-visual" aria-hidden="true">
        <div className="core-public-mark"><img src="/static/pruvs-mark.png" alt="" /></div>
        <div className="core-public-receipt"><span>{t("DINNER WITH FRIENDS")}</span><ReceiptText size={34}/><div><i/><i/><i/></div><strong>{t("Everyone has their share.")}</strong><span className="core-public-verified"><CheckCircle2 size={16}/> {t("Split clearly")}</span></div>
      </div>
    </div>
  </div>;
}

/** Uses existing /join/:token route; never sends invitation credentials to another origin. */
export {default as JoinByLink} from './JoinInvitation';

export function CaptureGuide() {
  return <section className="core-capture-intro" aria-label={t("Receipt capture instructions" )}><div className="core-capture-icon"><Camera size={27}/></div><div><span className="core-overline">{t("AI RECEIPT SCANNING")}</span><h2>{t("Ready to scan?")}</h2><p>{t("Keep the full receipt visible with clear lighting. You can crop or rotate before processing.")}</p></div><span className="core-capture-security"><LockKeyhole size={15}/> {t("Review before saving")}</span></section>;
}

export function ReceiptReviewGuide({ matched, currency }) {
  return <section className={'core-review-banner '+(matched?'is-matched':'needs-review')} role="status"><div className="core-review-symbol">{matched?<CheckCircle2 size={23}/>:<CircleHelp size={23}/>}</div><div><strong>{t(matched?'Items and receipt total match':'Check your receipt totals')}</strong><p>{matched?t('Check items and quantities')+' · '+(currency||'—'):t('Check the amounts before splitting')}</p></div></section>;
}

export function BillSummaryStrip({data,mine,currency}) {
  const total=Number(data.bill_total);
  const assigned=Number(data.assigned_total);
  const complete=data.status==='settled';
  const fields=[['Bill total with tip',data.grand_total],['Your share',mine?.total],['Still to split',data.remaining_total]];
  return <section className="allocation" aria-label={t('Bill overview')}>
    <div className="amounts">{fields.map(([label,value])=>
      <div key={label}><small>{t(label)}</small><strong key={value}>{money(value,currency)}</strong></div>)}</div>
    {total>0&&Number.isFinite(assigned)&&<progress max={total} value={Math.min(total,Math.max(0,assigned))} aria-label={t('Items allocated')}/>}
    {complete&&<strong className="split-complete"><CheckCircle2 size={20}/>{t('This bill split is complete.')}</strong>}
  </section>;
}

/** Numeric assignment state; blue means selected/allocated, never payment-confirmed. */
export function itemAllocationState(item, myParticipantId) {
  const assignments = item?.assignments || [];
  const own = assignments.filter(a => a.participant_id === myParticipantId)
    .reduce((total, a) => total + (Number(a.quantity) || 0), 0);
  const remaining = Math.max(0, Number(item?.remaining_quantity) || 0);
  const quantity = Math.max(0, Number(item?.quantity) || 0);
  return {
    own,
    max: own + remaining,
    unavailable: own + remaining <= .0001,
    selectedByMe: own > .0001,
    fullyAllocated: quantity > .0001 && remaining <= .0001,
    step: Number.isInteger(quantity) ? 1 : .001,
  };
}

/** Separate views keep the existing bill actions and data; URL query allows direct links. */
export function BillFlowNav({active='items',onChange=()=>{}}) {
  const sections=[['items','Select items',ClipboardList],['people','People & Payment',Users],['chat','Chat',MessageCircle]];
  if(active==='summary')active='people';
  return <nav className="core-bill-tabs v22-bill-tabs combined-bill-tabs has-chat" aria-label={t("Bill sections" )} role="tablist">
    {sections.map(([id,label,Icon],index)=><button type="button" role="tab" aria-selected={active===id}
      key={id} className={active===id?'is-active':sections.findIndex(([sectionId])=>sectionId===active)>index?'is-complete':''} onClick={()=>onChange(id)}
      aria-label={t(label)}>
      <span className="core-bill-tab-icon" aria-hidden="true"><Icon size={19}/></span>
      <span className="core-bill-tab-copy"><small>{id==='chat'?t('Conversation'):t('Step')+' '+(index+1)}</small><strong>{t(label)}</strong></span>
    </button>)}
  </nav>;
}

export function ProfileHeader({ user }) {
  const name=user?.name||user?.username||'Pruvs member';
  const initials=name.split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase();
  return <section className="core-profile-hero"><div className="core-profile-avatar" aria-hidden="true">{initials||'P'}</div><div><span className="core-overline">{t("MY PROFILE")}</span><h2>{name}</h2><p>{user?.email||'Your Pruvs account'}</p></div><div className="core-profile-check"><ShieldCheck size={19}/><span>{t("Account & preferences")}</span></div></section>;
}
