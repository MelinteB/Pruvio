import React,{useState} from 'react';
import {ShieldCheck,LogOut,Bot} from 'lucide-react';
import PilotAccess from './PilotAccess.jsx';
import CampaignAiScripts from './CampaignAiScripts.jsx';
import {BusinessFinance} from './BusinessBilling.jsx';
import './business-billing.css';
import './activation-journey.css';

/** Platform operators never see merchant setup or receipt/customer screens. */
export default function AdminWorkspace({token,operator,onLogout}){
  const [view,setView]=useState('approvals');
  return <div className="pruvs-admin-layout">
    <aside className="pruvs-admin-aside">
      <div className="pruvs-admin-brand"><ShieldCheck size={29}/> pruvs <span>admin</span></div>
      <div className="pruvs-admin-account"><strong>Pruvs Platform</strong><small>Merchant approvals</small></div>
      <button className={'pruvs-admin-nav '+(view==='approvals'?'is-active':'')} aria-current={view==='approvals'?'page':undefined} type="button" onClick={()=>setView('approvals')}><ShieldCheck size={18}/> Approval queue</button>
      <button className={'pruvs-admin-nav '+(view==='scripts'?'is-active':'')} aria-current={view==='scripts'?'page':undefined} type="button" onClick={()=>setView('scripts')}><Bot size={18}/> Campaign AI scripts</button>
      <button className={'pruvs-admin-nav '+(view==='billing'?'is-active':'')} aria-current={view==='billing'?'page':undefined} type="button" onClick={()=>setView('billing')}><ShieldCheck size={18}/> Subscriptions & finance</button>
      <button className="pruvs-admin-logout" type="button" onClick={onLogout}><LogOut size={18}/> Sign out</button>
    </aside>
    <main className="pruvs-admin-main">
      <div className="pruvs-admin-eyebrow">PRUVS ADMINISTRATION</div>
      {view==='approvals'?<><h1>Merchant approvals</h1>
        <p className="pruvs-admin-subtitle">Review activation requests and manage access. Decisions are recorded in the Business audit history.</p>
        <PilotAccess token={token} merchant={operator}/></>:view==='billing'?<><h1>Subscriptions & finance</h1><BusinessFinance token={token}/></>:<><h1>Campaign AI scripts</h1>
        <p className="pruvs-admin-subtitle">Set a private, professional creative playbook for each merchant user. Campaign edits also inform that user’s future drafts.</p>
        <CampaignAiScripts token={token}/></>}
    </main>
  </div>;
}
