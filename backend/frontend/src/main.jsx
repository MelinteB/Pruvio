import MobileReturn from './MobileReturn';
import {Appearance,applyAppearance,initialAppearance,useAppearance} from './Appearance';
import { t, setLanguage } from "./i18n";
import React, { useState, useEffect, useCallback, lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Routes, Route, NavLink, Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import liveLogo from "./live-logo.webp";
function LiveTab({size}){return <img width={size} height={size} src={liveLogo} alt=""/>}
import { MapPin, Home, ScanLine, ReceiptText, UserRound, Bell, ShieldCheck, HelpCircle, BriefcaseBusiness, Users, Gift, Plus, Menu, FolderKanban, Wallet } from 'lucide-react';
import { Context, Spinner, Message, useLoad, useApp, Title, Panel } from './common';
import { request, send, setIdentity, safeNext } from './api';
import { invitedBillDestination } from './join-return';
import ProjectInvitationPrompt from './professional/ProjectInvitationPrompt';
import ProjectChatAlerts from './professional/ProjectChatAlerts';
// Large routes load on demand. Each exported view retains its original API behavior.
const Live = lazy(() => import('./Live'));
const Auth = lazy(() => import('./Auth'));
const Membership = lazy(() => import('./Membership'));
const Rewards = lazy(() => import('./Rewards'));
const PromotionsPreview = lazy(() => import('./PromotionsPreview'));
const receiptRoute = () => import('./Receipts');
const BillsManager = lazy(() => import('./BillsManager'));
const History = lazy(() => receiptRoute().then(m => ({ default: m.History })));
const CORE_PROJECTS_ENABLED = import.meta.env.VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED === 'true';
const BillProjects = lazy(() => import('./BillProjects'));
const ProjectInviteJoin = lazy(() => import('./BillProjects').then(m=>({default:m.ProjectInviteJoin})));
const Upload = lazy(() => receiptRoute().then(m => ({ default: m.Upload })));
const Receipt = lazy(() => receiptRoute().then(m => ({ default: m.Receipt })));
const billRoute = () => import('./Bill');
const Bill = lazy(() => billRoute().then(m => ({ default: m.default })));
const Join = lazy(() => billRoute().then(m => ({ default: m.Join })));
const accountRoute = () => import('./Account');
const Account = lazy(() => accountRoute().then(m => ({ default: m.default })));
const CompanySettings = lazy(() => accountRoute().then(m => ({ default: m.CompanySettings })));
const noticeRoute = () => import('./Notifications');
const Notifications = lazy(() => noticeRoute().then(m => ({ default: m.default })));
const NotificationOpen = lazy(() => noticeRoute().then(m => ({ default: m.NotificationOpen })));
const Admin = lazy(() => import('./Admin'));
const Inbox = lazy(() => import('./Inbox'));
import PdfQueue from './PdfQueue';
const expenseRoute = () => import('./Expenses');
const Expenses = lazy(() => expenseRoute().then(m => ({ default: m.Expenses })));
const ExpenseNew = lazy(() => expenseRoute().then(m => ({ default: m.ExpenseNew })));
const ExpenseView = lazy(() => expenseRoute().then(m => ({ default: m.ExpenseView })));
import './style.css';
import './ui-refresh.css';
import './professional-ui.css';
import { Welcome, JoinByLink } from './professional/CorePages';
import './core-experience.css';
import './bill-projects.css';
import './lightweight-ui.css';
import { ReleaseUpdateBanner,CLIENT_RELEASE } from './professional/ReleaseUpdateBanner';
import './release-update.css';
import './organized-workspace.css';
import './invite-dialog.css';
import './floating-bill-workspace.css';
import './participant-colors.css';
import './receipt-paper.css';
import './core-v7140.css';
import './pruvs-stage-v7149.css';
import './pruvs-stage-v7150.css';
import '../../shared_ui/pruvs-2027-tokens.css';
import '../../shared_ui/pruvs-campaign-card-2027.css';
import './core-2027.css';
import './core-v7160-brand.css';
import './core-v7161-responsive.css';
import './pocket.css';
import './motion.css';
import './clarity.css';
import './appearance.css';
import './panorama.css';
import './paper-studio.css';
applyAppearance(initialAppearance());
import {Connection} from './Pocket';
const PRUVS_REWARDS_UI_ENABLED = import.meta.env.VITE_PRUVS_LOYALTY_UI_ENABLED === 'true';
function Guard({
  children,
  admin = false
}) {
  const {
      user,
      loading
    } = useApp(),
    location = useLocation();
  if (loading) return <Spinner />;
  // Following a bill invitation is an explicit action. Preserve it across authentication
  // and join/open that exact bill once the user signs in (no external redirects).
  const joinToken = location.pathname.match(/^\/join\/([A-Za-z0-9_-]+)\/?$/)?.[1];
  const next = joinToken ? `/join/${joinToken}?autojoin=1` : location.pathname + location.search + location.hash;
  if (!user) return <Navigate to={'/login?next=' + encodeURIComponent(next)} replace />;
  if (admin && !user.is_admin) return <Message error={t("Administrator access is required.")} />;
  return children;
}
function Legal({
  kind
}) {
  const {
      language
    } = useApp(),
    {
      data,
      error,
      loading
    } = useLoad(() => request('/legal/' + kind + '?lang=' + language), [kind, language]);
  return loading ? <Spinner /> : error ? <Message error={error} /> : <><Title eyebrow={t("PRUVS" )} title={data.title}>{data.version}</Title><Panel>{data.sections.map(([title, text]) => <section key={title} className="legal-section"><h2>{title}</h2><p>{text}</p></section>)}</Panel></>;
}
function Support() {
  const {
    config
  } = useApp();
  return <><Title eyebrow={t("HERE TO HELP" )} title={t("Help & support")} /><Panel>{[[t("When do I need an email code?"), t("At registration, password recovery, contact changes and account deletion. Password and passkey sign-in do not require a browser OTP.")], [t("How does splitting work?"), t("Scan a receipt, choose the number of people and share the invitation. Participants sign in and select quantities. The owner settles the bill when all items are assigned.")], [t("Why can OCR be wrong?"), t("Extraction and translation are automated. Review quantities, discounts, prices, currency and totals against the original receipt.")], [t("Does Pruvs move money?"), t("No. Payments go directly to the owner using their Revolut link or bank details. A paid status is self-reported, not bank confirmation.")], [t("Why did my notification not arrive?"), t("Check device permissions, Focus/Do Not Disturb and internet access. On iPhone install Pruvs on the Home Screen. Open Notifications and send a new test.")], [t("What happens if the connection drops?"), t("The bill reconnects automatically. Changes only count once accepted by the server; wait for reconnection before selecting more items.")]].map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}<h3>{t("Contact")}</h3>{config?.support_email ? <a href={'mailto:' + config.support_email}>{config.support_email}</a> : <p>{t("Support email has not been configured.")}</p>}</Panel></>;
}
class ErrorBoundary extends React.Component {
  state = {
    error: false
  };
  static getDerivedStateFromError() {
    return {
      error: true
    };
  }
  render() {
    return this.state.error ? <div className="panel"><h2>{t("We couldn't display this page.")}</h2><p>{t("Your saved data has not been changed.")}</p><button onClick={() => location.reload()}>{t("Reload Pruvs")}</button></div> : this.props.children;
  }
}
function App() {
  useAppearance();
  const [session, setSession] = useState(null),
    [loading, setLoading] = useState(true),
    [config, setConfig] = useState(null),
    [unreadCount, setUnreadCount] = useState(0),
    [membership, setMembership] = useState(null),
    [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  useEffect(() => { setMobileMenuOpen(false); }, [location.pathname, session?.user?.id]);
  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    const onEscape = event => { if (event.key === 'Escape') setMobileMenuOpen(false); };
    document.addEventListener('keydown', onEscape);
    return () => document.removeEventListener('keydown', onEscape);
  }, [mobileMenuOpen]);
  const refreshSeq=React.useRef(0);
  const accept = useCallback((value,announce=true) => {
    refreshSeq.current++;
    if(setIdentity(value)){
      setMembership(null);
      setUnreadCount(0);
      setMobileMenuOpen(false);
      if(announce){
        // No credentials or account details are shared between tabs.
        try{localStorage.setItem('pruvs:session-change',String(Date.now())+'-'+Math.random())}catch{}
      }
    }
    setSession(value);
    setLoading(false);
  }, []);
  const refresh = useCallback(async () => {
    const sequence=++refreshSeq.current;
    try {
      const data = await request('/me');
      if(sequence!==refreshSeq.current)return;
      accept(data,false);
      return data;
    } catch (e) {
      if(sequence!==refreshSeq.current)return;
      if (e.status === 401) accept(null,false);else throw e;
    } finally {
      if(sequence===refreshSeq.current)setLoading(false);
    }
  }, [accept]);
  useEffect(() => {
    refresh().catch(() => {});
    request('/config').then(setConfig).catch(() => {});
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/service-worker.js?v='+CLIENT_RELEASE, {
      scope: '/'
    }).catch(() => {});
    const pauseMotion=()=>document.querySelector('.core-experience')?.toggleAttribute('data-paused',document.hidden);
    document.addEventListener('visibilitychange',pauseMotion);pauseMotion();
    const focus = () => refresh().catch(() => {});
    const onSessionChange=event=>{
      if(event.key!=='pruvs:session-change')return;
      accept(null,false);
      setLoading(true);
      focus();
    };
    window.addEventListener('storage',onSessionChange);
    window.addEventListener('focus', focus);
    return () => {window.removeEventListener('storage',onSessionChange);window.removeEventListener('focus', focus);document.removeEventListener('visibilitychange',pauseMotion)};
  }, []);
  useEffect(() => {
    window.scrollTo(0, 0);
    document.title = 'Pruvs · ' + (location.pathname === '/' ? t("Home") : location.pathname.split('/')[1]);
  }, [location.pathname]);
  async function logout() {
    await send('/auth/logout');
    accept(null);
    if ('serviceWorker' in navigator) {
      const r = await navigator.serviceWorker.getRegistration('/');
      const sub = await r?.pushManager.getSubscription();
      if (sub) await sub.unsubscribe();
      for (const n of (await r?.getNotifications()) || []) n.close();
    }
    localStorage.removeItem('pruvs-push-device');
  }
  const user = session?.user;
  useEffect(() => {
    if (!user) { setUnreadCount(0); return; }
    let active = true;
    const checkInbox = () => {
      if (!active || document.hidden) return;
      return request('/inbox/unread-count').then(data => {
        if (active) setUnreadCount(data.unread_count || 0);
      }).catch(() => {});
    };
    checkInbox();
    const interval = window.setInterval(checkInbox, 60000);
    document.addEventListener('visibilitychange', checkInbox);
    window.addEventListener('focus', checkInbox);
    window.addEventListener('pruvs:inbox-updated', checkInbox);
    return () => {
      active = false;
      window.clearInterval(interval);
      document.removeEventListener('visibilitychange', checkInbox);
      window.removeEventListener('focus', checkInbox);
      window.removeEventListener('pruvs:inbox-updated', checkInbox);
    };
  }, [user?.id, location.pathname]);
  const refreshMembership = useCallback(async () => {
    if (!session?.user?.id) { setMembership(null); return null; }
    try {
      const next = await request('/commerce/status');
      setMembership(next);
      return next;
    } catch (e) { if(e?.code!=='session_changed')setMembership(null); return null; }
  }, [session?.user?.id]);
  useEffect(() => {
    if (!session?.user?.id) { setMembership(null); return; }
    refreshMembership();
    const onFocus = () => {
      if (!document.hidden) refreshMembership();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    window.addEventListener('pruvs:membership-updated', onFocus);
    const timer = window.setInterval(onFocus, 120000);
    return () => {
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      window.removeEventListener('pruvs:membership-updated', onFocus);
      window.clearInterval(timer);
    };
  }, [session?.user?.id, refreshMembership]);
  const [guestLanguage, setGuestLanguage] = useState(() => {
    try {
      const saved = localStorage.getItem('pruvs-language');
      if (saved === 'en' || saved === 'ro') return saved;
    } catch {}
    return /^ro(?:-|$)/i.test(navigator.language) ? 'ro' : 'en';
  });
  const [savingLanguage, setSavingLanguage] = useState(false);
  const [languageError, setLanguageError] = useState('');
  const language = user?.preferred_language || guestLanguage;
  setLanguage(language);

  async function chooseLanguage(next) {
    if (savingLanguage || !['ro', 'en'].includes(next)) return;
    setLanguageError('');
    if (user) {
      setSavingLanguage(true);
      try {
        await send('/account', {preferred_language: next}, 'PATCH');
        await refresh();
      } catch {
        setLanguageError(t('Could not save your language. Try again.'));
        return;
      } finally { setSavingLanguage(false); }
    }
    setGuestLanguage(next);
    try { localStorage.setItem('pruvs-language', next); } catch {}
  }
  if(loading)return <div className="app core-experience boot"><Spinner/></div>;
  // Authorization is a dedicated return screen, never the full web dashboard.
  if(location.pathname==='/mobile-return'&&user)return <Context.Provider value={{user,loading,config,accept,refresh,language,chooseLanguage,logout}}><div className="app core-experience"><main className="content"><MobileReturn/></main></div></Context.Provider>;
  const nav = [['/', t("Home"), Home], ['/upload', t("Scan"), ScanLine], ['/live','Pruvs Live',MapPin], ['/bills', t("Bills"), Users], ...(CORE_PROJECTS_ENABLED ? [['/projects',t('Projects'),FolderKanban]] : []), ['/history', t("History"), ReceiptText], ['/expenses', t("Expenses"), BriefcaseBusiness], ...(PRUVS_REWARDS_UI_ENABLED ? [['/rewards', t("Wallet & Rewards"), Wallet]] : []), ['/inbox', t("Inbox"), Bell], ['/account', t("Account"), UserRound], ...(user?.is_admin ? [['/admin', t("Admin"), ShieldCheck]] : [])];
  return <Context.Provider value={{
    user,
    loading,
    config,
    accept,
    refresh,
    membership,
    refreshMembership,
    language, chooseLanguage,
    logout
  }}><div className={'app pruvs-professional core-experience'+(user?' with-sidebar':'')+(!/^\/(admin|terms|privacy)(\/|$)/.test(location.pathname)?' paper-core':'')}><a className="skip-link" href="#main-content">{t('Skip to content')}</a><header className="topbar"><div className="brand-membership"><Link to="/" className="brand" aria-label="Pruvs"><span aria-hidden="true" className="paper-logo">pruvs</span><picture><source type="image/webp" srcSet="/static/pruvs-logo-compact.webp"/><img src="/static/pruvs-logo.png" alt={t("Pruvs" )} width="146" height="53" decoding="async" /></picture></Link>{user && <Link to="/subscription" className={"membership-plan-badge plan-" + (membership?.plan || "pending")} title={t("View subscriptions and Pruvs Credits" )} aria-label={membership?.plan ? t("Subscription") + ": " + (({free:t("Free"),plus:"Plus",business:"Pro"})[membership.plan] || membership.plan) : t("Subscription loading")}>{membership?.plan ? (({free:'Free',plus:'Plus',business:'Pro'})[membership.plan]||membership.plan).toUpperCase() : "…"}</Link>}</div><div className="row">{user?<Link className="blue-inbox" to="/inbox" aria-label={t('Inbox')+(unreadCount?' ('+unreadCount+')':'')}><Bell size={22}/>{unreadCount>0&&<b aria-hidden="true">{unreadCount>99?'99+':unreadCount}</b>}</Link>:<><Appearance compact/><div className="core-language-switch" role="group" aria-label={t('Language')}>{['ro','en'].map(code => <button key={code} type="button" lang={code} aria-label={code === 'ro' ? 'RO · Română' : 'EN · English'} aria-pressed={language === code} disabled={savingLanguage} onClick={() => chooseLanguage(code)}>{code.toUpperCase()}</button>)}</div><Link to="/support" className="help-link" aria-label={t("Help")}><HelpCircle size={19} /><span>{t("Help")}</span></Link></>}{user ? <Link to="/account" className="avatar" aria-label={t("Account")} title={user.name}>{(user.name || user.username || 'P').slice(0, 1).toUpperCase()}</Link> : location.pathname!=="/login" && location.pathname!=="/" && <Link className="secondary small" to="/login">{t("Sign in")}</Link>}</div></header>
 {user && <aside className="sidebar">{nav.map(([url, label, Icon]) => <NavLink key={url} to={url} end={url === '/' || url === '/admin' || url === '/expenses'}><Icon size={20} /><span>{label}</span>{url === '/inbox' && unreadCount > 0 && <span className="inbox-unread-count" aria-label={`${unreadCount} ${t('unread')}`}>{unreadCount > 99 ? '99+' : unreadCount}</span>}</NavLink>)}<div className="sidebar-bottom"><small>{t("v")}{CLIENT_RELEASE}</small></div></aside>}
 <main id="main-content" data-page={location.pathname.split("/")[1]||"home"} className="content" tabIndex="-1">{languageError && <Message error={languageError}/>}<Connection/><ReleaseUpdateBanner /><PdfQueue key={user?.id||"guest"} uid={user?.id}><ErrorBoundary key={(user?.id || "guest") + ":" + location.pathname}><Suspense fallback={<div className="core-route-loading" role="status" aria-live="polite"><Spinner /></div>}><Routes>
 <Route path="/mobile-return" element={<Guard><MobileReturn/></Guard>} />
 <Route path="/login" element={user ? <Navigate to={safeNext(new URLSearchParams(location.search).get("next"))} replace /> : <Auth key="login" />} /><Route path="/register" element={user ? <Navigate to={invitedBillDestination(new URLSearchParams(location.search).get("next")) || safeNext(new URLSearchParams(location.search).get("next"))} replace /> : <Auth key="register" mode="register" />} /><Route path="/reset" element={<Auth key="reset" mode="reset" />} /><Route path="/reset-password" element={<Navigate to="/reset" />} /><Route path="/password-reset" element={<Navigate to="/reset" />} />
 <Route path="/live" element={<Guard><Live key={user?.id}/></Guard>}/> <Route path="/" element={user ? <Guard><History home>{PRUVS_REWARDS_UI_ENABLED&&<PromotionsPreview/>}</History></Guard> : <Welcome />} /><Route path="/join" element={<Guard><JoinByLink /></Guard>} /><Route path="/bills" element={<Guard><BillsManager /></Guard>} />{CORE_PROJECTS_ENABLED && <Route path="/projects" element={<Guard><BillProjects /></Guard>} />}{CORE_PROJECTS_ENABLED && <Route path="/projects/join/:token" element={<Guard><ProjectInviteJoin /></Guard>} />}{CORE_PROJECTS_ENABLED && <Route path="/projects/:id" element={<Guard><BillProjects /></Guard>} />}<Route path="/history" element={<Guard><History /></Guard>} /><Route path="/expenses" element={<Guard><Expenses /></Guard>} /><Route path="/expenses/new" element={<Guard><ExpenseNew /></Guard>} /><Route path="/expenses/:id" element={<Guard><ExpenseView /></Guard>} />{PRUVS_REWARDS_UI_ENABLED && <Route path="/rewards" element={<Guard><Rewards /></Guard>} />}<Route path="/upload" element={<Guard><Upload /></Guard>} /><Route path="/receipt/:id" element={<Guard><Receipt /></Guard>} /><Route path="/bill/:token" element={<Guard><Bill /></Guard>} /><Route path="/join/:token" element={<Guard><Join /></Guard>} /><Route path="/subscription" element={<Guard><><h1 className="sr-pocket">{t("Subscriptions & Pruvs Credits")}</h1><Membership /></></Guard>} /><Route path="/account" element={<Guard><Account /></Guard>} /><Route path="/account/companies" element={<Guard><CompanySettings /></Guard>} /><Route path="/inbox" element={<Guard><Inbox /></Guard>} /><Route path="/account/notifications" element={<Guard><Navigate to="/account#preferences" replace /></Guard>} /><Route path="/notifications" element={<Guard>{location.search.includes('enrol=1') || location.hash.startsWith('#confirm=') ? <Notifications /> : <Navigate to="/account#preferences" replace />}</Guard>} /><Route path="/notifications/open/:id" element={<Guard><NotificationOpen /></Guard>} /><Route path="/admin/*" element={<Guard admin><Admin /></Guard>} /><Route path="/terms" element={<Legal kind="terms" />} /><Route path="/privacy" element={<Legal kind="privacy" />} /><Route path="/support" element={<Support />} /><Route path="*" element={<Panel><h1>{t("Page not found")}</h1><Link to="/">{t("Back to Pruvs")}</Link></Panel>} />
 </Routes></Suspense></ErrorBoundary></PdfQueue><footer><span>{t("© Pruvs")}</span><Link to="/terms">{t("Terms")}</Link><Link to="/privacy">{t("Privacy")}</Link><Link to="/support">{t("Support")}</Link></footer></main>
 {user && <>
   <nav className="mobile-nav core-mobile-nav core-v7161-nav" aria-label={t('Main navigation')}>
     {[['/', t('Home'), Home], ['/live','Live',LiveTab]].map(([url,label,Icon])=>
       <NavLink to={url} key={url} end={url==='/'}><Icon size={21}/><span>{label}</span></NavLink>)}
     <Link to="/upload" className="core-v7161-scan-tab" aria-label={t('Scan a receipt')}><ScanLine size={22}/><span>{t('Scan')}</span></Link>
     <NavLink to={PRUVS_REWARDS_UI_ENABLED?'/rewards':'/history'}><Wallet size={21}/><span>{PRUVS_REWARDS_UI_ENABLED?t('Wallet'):t('History')}</span></NavLink>
     <button type="button" className={'core-v7161-more-tab'+(mobileMenuOpen?' active':'')}
       aria-haspopup="dialog" aria-expanded={mobileMenuOpen} aria-controls="core-more-menu"
       onClick={()=>setMobileMenuOpen(value=>!value)}>
       <Menu size={21}/><span>{t('More')}</span>{unreadCount>0&&<i className="core-v7161-more-dot" aria-label={`${unreadCount} unread messages`}/>}
     </button>
   </nav>
   {mobileMenuOpen&&<div className="core-v7161-menu-backdrop" onClick={()=>setMobileMenuOpen(false)}>
     <section id="core-more-menu" className="core-v7161-menu-sheet" role="dialog"
       aria-modal="true" aria-label={t("More navigation")} onClick={event=>event.stopPropagation()}>
       <header><strong>{t("More")}</strong><Appearance compact/><button type="button" autoFocus onClick={()=>setMobileMenuOpen(false)} aria-label={t("Close menu")}>{t("Close")}</button></header>
       <div className="core-v7161-menu-links">
         {[['/bills',t('Bills'),Users],['/history',t('Receipt history'),ReceiptText],
           ['/inbox',t('Inbox'),Bell],
           ['/expenses',t('Expenses'),BriefcaseBusiness],
           ...(CORE_PROJECTS_ENABLED?[['/projects',t('Projects'),FolderKanban]]:[]),
           ['/account',t('Account'),UserRound],
           ['/subscription',t('Membership'),Wallet],
           ['/support',t('Help & support'),HelpCircle],
           ...(user?.is_admin?[['/admin',t('Admin'),ShieldCheck]]:[])
         ].map(([url,label,Icon])=>
           <NavLink key={url} to={url} onClick={()=>setMobileMenuOpen(false)}>
             <Icon size={20}/><span>{label}</span>{url==='/inbox'&&unreadCount>0&&<b>{unreadCount>99?'99+':unreadCount}</b>}
           </NavLink>)}
       </div>
     </section>
   </div>}
 </>}{user&&<React.Fragment key={user.id}>{CORE_PROJECTS_ENABLED&&<ProjectInvitationPrompt userId={user.id}/>}<ProjectChatAlerts userId={user.id} projectsEnabled={CORE_PROJECTS_ENABLED}/></React.Fragment>}</div></Context.Provider>;
}
createRoot(document.getElementById('root')).render(<BrowserRouter><App /></BrowserRouter>);
