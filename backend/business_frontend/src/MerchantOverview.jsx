import React from 'react';
import {onboardingState} from './merchantOnboarding.js';
import './merchant-onboarding.css';
import {
  ArrowRight,ArrowUpRight,BarChart3,Check,CheckCircle2,Clock3,
  Gift,MapPin,ReceiptText,ScanLine,ShieldCheck,Sparkles,Store,Target,UsersRound,
} from 'lucide-react';
import './merchant-overview-v0615.css';
import {useBusinessLanguage} from './i18n.jsx';

/**
 * Operational command center. Every number comes from merchant-scoped API data;
 * no fake growth KPIs or paid-transfer claims. All actions navigate to real views.
 */
export default function MerchantOverview({
  merchantName='',stats,stores=[],programs=[],claims=[],promotions=[],onNavigate,onAddStore,onAddProgram,canManage=false,selectedLocation='',selectedProgram='',onSelectLocation,onSelectProgram,onSetupAction,
}){
  const {t}=useBusinessLanguage();
  const published=programs.filter(p=>p.status==='published');
  const setup=onboardingState({stores,programs,promotions,selectedLocation,selectedProgram});
  const completed=setup.steps.filter(step=>step.done).length;
  const next=setup.steps.find(step=>!step.done);
  const pending=Number(stats?.pending_claims??0);
  const cards=[
    {title:t('Locations'),value:stats?.stores??0,description:t('Registered merchant locations'),Icon:MapPin,to:'stores'},
    {title:t('Loyalty programs'),value:stats?.programs??0,description:t('{count} published',{count:published.length}),Icon:Gift,to:'loyalty'},
    {title:t('Receipt reviews'),value:pending,description:t('Awaiting verification'),Icon:ReceiptText,to:'claims'},
    {title:t('Rewards redeemed'),value:stats?.redeemed_rewards??0,description:t('Recorded merchant redemptions'),Icon:CheckCircle2,to:'integrations'},
  ];
  const definitions=[
    ['Location','Create or select an active merchant location',MapPin],
    ['Loyalty','Configure and publish the loyalty program',Gift],
    ['Campaign','Create or reuse a campaign draft',Sparkles],
    ['Publish','Review eligibility and explicitly publish the campaign',CheckCircle2],
  ];
  const act=step=>onSetupAction?.(step,setup);
  return <div className="pruvs-biz-command">
    <section className="pruvs-biz-command-hero" aria-label={t('Merchant overview')}>
      <div className="pruvs-biz-command-copy">
        <div className="pruvs-biz-command-kicker"><span className="pruvs-biz-command-signal"/> {t('YOUR BUSINESS · ALL IN ONE PLACE')}</div>
        <h2>{t('Turn every great visit')}<br/><span>{t('into the next one.')}</span></h2>
        <p>{t('Welcome to {merchant}. Build campaigns around real products, verify customer purchases and grow loyalty on your terms.',{merchant:merchantName||t('your merchant workspace')})}</p>
        <div className="pruvs-biz-command-hero-actions">
          <button type="button" className="pruvs-biz-command-main-cta" onClick={()=>canManage&&next?act(next.id):onNavigate('campaigns')}><Sparkles size={19}/> {t(canManage&&next?'Continue setup':'Open Campaign Studio')} <ArrowUpRight size={18}/></button>
          <button type="button" className="pruvs-biz-command-ghost" onClick={()=>onNavigate('claims')}><ScanLine size={18}/> {t('Review receipts')}</button>
        </div>
        <div className="pruvs-biz-command-fine"><ShieldCheck size={15}/> {t('Your campaigns are merchant-controlled. Nothing publishes automatically.')}</div>
      </div>
      <div className="pruvs-biz-command-art" aria-hidden="true">
        <div className="pruvs-biz-command-orbit orbit-a"/>
        <div className="pruvs-biz-command-orbit orbit-b"/>
        <div className="pruvs-biz-command-art-card">
          <div className="pruvs-biz-command-art-top"><img src="/business/business-favicon.svg" alt=""/><span>PRUVS BUSINESS</span><Sparkles size={17}/></div>
          <div className="pruvs-biz-command-art-visual"><span>{t('YOUR NEXT CAMPAIGN')}</span><strong>{t('Show what makes you memorable.')}</strong><div className="pruvs-biz-command-art-shape"/></div>
          <div className="pruvs-biz-command-art-bottom"><span className="pruvs-biz-command-art-pulse"/><b>{t('From a picture to an offer')}</b><ArrowUpRight size={15}/></div>
        </div>
        <span className="pruvs-biz-command-floating"><Target size={16}/> {t('Built for repeat visits')}</span>
      </div>
    </section>
    <div className="pruvs-biz-command-heading"><div><span className="pruvs-biz-overline">{t('THE PULSE')}</span><h2>{t('Your workspace at a glance')}</h2><p>{t('Operational counts from your merchant account.')}</p></div><button type="button" onClick={()=>onNavigate('integrations')}>{t('View integrations')} <ArrowUpRight size={16}/></button></div>
    <section className="pruvs-biz-command-kpis" aria-label="Merchant operating metrics">
      {cards.map(({title,value,description,Icon,to})=><button type="button" key={title} className="pruvs-biz-command-metric" onClick={()=>onNavigate(to)}>
        <span className="pruvs-biz-command-metric-top"><span>{title}</span><span className="pruvs-biz-command-metric-icon"><Icon size={21}/></span></span>
        <strong>{value}</strong><span className="pruvs-biz-command-metric-foot"><small>{description}</small><ArrowUpRight size={16}/></span>
      </button>)}
    </section>
    <div className="pruvs-biz-command-lower">
      <section className="pruvs-biz-setup merchant-onboarding">
        <div className="pruvs-biz-panel-head"><div><span className="pruvs-biz-overline">{t('GET READY TO GROW')}</span><h2>{t('Launch your loyalty campaign')}</h2></div><span>{completed}/4</span></div>
        {setup.locations.length>0&&<label className="field"><span>{t('Store location')}</span><select value={setup.location?.id||''} onChange={event=>onSelectLocation?.(event.target.value)}>{setup.locations.map(location=><option key={location.id} value={location.id}>{location.name}</option>)}</select></label>}
        {setup.candidates.length>1&&<label className="field"><span>{t('Loyalty program')}</span><select value={setup.program?.id||''} onChange={event=>onSelectProgram?.(event.target.value)}>{setup.candidates.map(program=><option key={program.id} value={program.id}>{program.title} · {t(program.status)}</option>)}</select></label>}
        <div className="pruvs-biz-setup-track" aria-label={t('{completed} of 4 onboarding steps complete',{completed})}><div style={{width:(completed/4*100)+'%'}}/></div>
        <div className="pruvs-biz-setup-steps">
          {setup.steps.map((step,index)=>{const [name,detail,Icon]=definitions[index];return <button type="button" key={step.id} disabled={!canManage||!step.enabled} onClick={()=>act(step.id)}>
            <span className={'pruvs-biz-setup-status '+(step.done?'done':'')}>{step.done?<Check size={18}/>:<Icon size={18}/>}</span>
            <span className="pruvs-biz-setup-copy"><b>{t(name)}</b><small>{t(detail)}</small>{step.id==='loyalty'&&setup.program&&<small>{setup.program.title}</small>}{['campaign','publish'].includes(step.id)&&setup.campaign&&<small>{setup.campaign.headline}</small>}</span>
            <span className="pruvs-biz-setup-status-label">{t(step.done?'Complete':step.enabled?'Continue':'Locked')} <ArrowRight size={15}/></span>
          </button>})}
        </div>
        {canManage&&next&&<button type="button" className="btn primary full" onClick={()=>act(next.id)}>{t('Continue setup')} <ArrowRight size={16}/></button>}
        {!canManage&&<p className="helper">{t('Only owners and managers can configure campaigns.')}</p>}
        {!next&&<p role="status">{t('Your campaign is live for this location.')}</p>}
        <small>{t('Nothing publishes automatically. Existing programs and drafts are reused.')}</small>
      </section>
      <section className="pruvs-biz-next-campaign">
        <span className="pruvs-biz-overline">{t('CAMPAIGN ENGINE')}</span><div className="pruvs-biz-next-visual"><img src="/business/business-favicon.svg" alt=""/><span><Sparkles size={18}/></span></div>
        <h2>{t('Real picture.')}<br/>{t('Remarkable campaign.')}</h2>
        <p>{t('Start with your product photograph, shape the message with AI and preview the offer exactly as customers will see it in Pruvs Core.')}</p>
        <button type="button" onClick={()=>onNavigate('campaigns')}>{t('Create a campaign')} <ArrowUpRight size={17}/></button>
        <small>{t('AI generation may incur provider charges. The merchant reviews every promotion.')}</small>
      </section>
    </div>
  </div>;
}
