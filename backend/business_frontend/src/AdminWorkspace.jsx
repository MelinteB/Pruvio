import LiveAdmin from './LiveAdmin.jsx';
import React,{useState} from 'react';
import {ShieldCheck,LogOut,Bot} from 'lucide-react';
import PilotAccess from './PilotAccess.jsx';
import MerchantReviews from './MerchantReviews.jsx';
import CampaignAiScripts from './CampaignAiScripts.jsx';
import {BusinessFinance} from './BusinessBilling.jsx';
import {useBusinessLanguage,LanguageSwitcher} from './i18n.jsx';
import './business-billing.css';
import './activation-journey.css';

/** Platform operators never see merchant setup or receipt/customer screens. */
export default function AdminWorkspace({token,operator,onLogout}){
  const {t}=useBusinessLanguage();
  const [view,setView]=useState('merchant-reviews');
  return <div className="pruvs-admin-layout">
    <aside className="pruvs-admin-aside">
      <div className="pruvs-admin-brand"><ShieldCheck size={29}/> pruvs <span>admin</span></div>
      <LanguageSwitcher/>
      <div className="pruvs-admin-account"><strong>Pruvs Platform</strong><small>{t("Merchant approvals")}</small></div>
      <button className={'pruvs-admin-nav '+(view==='merchant-reviews'?'is-active':'')} aria-current={view==='merchant-reviews'?'page':undefined} type="button" onClick={()=>setView('merchant-reviews')}><ShieldCheck size={18}/> {t("Merchant applications")}</button>
      <button className={'pruvs-admin-nav '+(view==='approvals'?'is-active':'')} aria-current={view==='approvals'?'page':undefined} type="button" onClick={()=>setView('approvals')}><ShieldCheck size={18}/> {t("Program approvals")}</button>
      <button className={'pruvs-admin-nav '+(view==='scripts'?'is-active':'')} aria-current={view==='scripts'?'page':undefined} type="button" onClick={()=>setView('scripts')}><Bot size={18}/> {t("Campaign AI scripts")}</button>
      <button className={'pruvs-admin-nav '+(view==='billing'?'is-active':'')} aria-current={view==='billing'?'page':undefined} type="button" onClick={()=>setView('billing')}><ShieldCheck size={18}/> {t("Subscriptions & finance")}</button>
      <button className='pruvs-admin-nav' type='button' onClick={()=>setView('live')}>Live venues</button>
      <button className="pruvs-admin-logout" type="button" onClick={onLogout}><LogOut size={18}/> {t("Sign out")}</button>
    </aside>
    <main className="pruvs-admin-main">
      <div className="pruvs-admin-eyebrow">{t("PRUVS ADMINISTRATION")}</div>
      {view==='live'?<LiveAdmin token={token}/>:view==='merchant-reviews'?<><h1>{t("Merchant applications")}</h1>
        <p className="pruvs-admin-subtitle">{t("Review verified merchant registrations before account activation.")}</p>
        <MerchantReviews token={token}/></>:view==='approvals'?<><h1>{t("Program approvals")}</h1>
        <p className="pruvs-admin-subtitle">{t("Review activation requests and manage access. Decisions are recorded in the Business audit history.")}</p>
        <PilotAccess token={token} merchant={operator}/></>:view==='billing'?<><h1>{t("Subscriptions & finance")}</h1><BusinessFinance token={token}/></>:<><h1>{t("Campaign AI scripts")}</h1>
        <p className="pruvs-admin-subtitle">{t("Set a private, professional creative playbook for each merchant user. Campaign edits also inform that user’s future drafts.")}</p>
        <CampaignAiScripts token={token}/></>}
    </main>
  </div>;
}
