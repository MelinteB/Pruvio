import {Mark} from './Motion';
import { t } from "./i18n";
import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Fingerprint, ArrowRight, ScanLine, Users, ShieldCheck } from 'lucide-react';
import { request, send, credential, safeNext } from './api';
import { invitedBillDestination } from './join-return';
import { Field, Check, Message, useApp, useLoad } from './common';
import LoginMethodGrid from './LoginMethodGrid';
import PhoneNumberField from './PhoneNumberField';
function usernameFromName(value){
  const parts=(value||'').trim().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().split(/\s+/).map(p=>p.replace(/[^a-z0-9-]/g,'')).filter(Boolean);
  const base=parts.length>1?parts[0]+'.'+parts[parts.length-1]:parts[0]||'';
  return base&&base.length<3?'user.'+base:base.slice(0,80);
}
export default function Auth({
  mode = 'login'
}) {
  const {
    config, language, chooseLanguage,
    accept
  } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const storageKey='pruvs-pending-'+mode;
  const [pending,setPending]=useState(()=>{try{const d=JSON.parse(sessionStorage.getItem(storageKey)||'null');return d&&d.expires>Date.now()?d:null}catch{return null}});
  // The email verification screen may reload before registration is complete.
  // A pending invitation must survive that reload without leaving this browser tab.
  const returnTo = params.get('next') || pending?.next || '';
  const [form, setForm] = useState(pending?{email:pending.email,phone_country:'RO'}:{phone_country:'RO'}),
    [usernameEdited,setUsernameEdited]=useState(false),
    [challenge, setChallenge] = useState(pending?.challenge||null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [done, setDone] = useState(false),
    [socialPending, setSocialPending] = useState(null),
    [socialNotice, setSocialNotice] = useState(''),
    [passkeySignup,setPasskeySignup]=useState(false),
    [passkeyOptions,setPasskeyOptions]=useState(null);
  const linkMode=mode==='login' && params.get('social')==='link';
  const [linkEmail,setLinkEmail]=useState('');
  const [linkCode,setLinkCode]=useState('');
  const [linkChallenge,setLinkChallenge]=useState(null);
  const [linkNotice,setLinkNotice]=useState('');
  const socialProviders = useLoad(() => request('/auth/social/providers'), []);
  useEffect(() => {
    if (!linkMode && (mode !== 'register' || params.get('social') !== 'pending')) return;
    let active = true;
    request('/auth/social/pending').then(data => {
      if (!active) return;
      setSocialPending(data);
      if(linkMode)setLinkEmail(data.email||'');
      setForm(current => ({...current, name: current.name || data.name || '',
        email: data.email || current.email || '',phone_country:current.phone_country || 'RO',phone_number:current.phone_number || data.phone_number || ''}));
    }).catch(() => {if(active)setSocialNotice('Social registration expired. Start again or register with email.');});
    return () => {active = false;};
  }, [mode, params.get('social'), linkMode]);

  useEffect(()=>{if(mode==='login')return;if(passkeySignup){sessionStorage.removeItem(storageKey);return;}if(challenge&&!done)sessionStorage.setItem(storageKey,JSON.stringify({email:challenge.email||form.email,challenge,next:safeNext(returnTo),expires:Date.now()+15*60*1000}));else sessionStorage.removeItem(storageKey)},[challenge,done,returnTo,passkeySignup]);
  const set = (k, v) => {
    if(k==='username')setUsernameEdited(true);
    setForm(f=>({...f,[k]:v,...(k==='name'&&!usernameEdited?{username:usernameFromName(v)}:{})}));
  };
  const input = (key, label, type = 'text', required = true) => <Field label={label} type={type} value={key==='username'&&!usernameEdited?usernameFromName(form.name):form[key] || ''} required={required} autoComplete={key === 'password' ? mode === 'login' ? 'current-password' : 'new-password' : key==='identifier'?'username':key==='code'?'one-time-code':key} onChange={e => set(key, e.target.value)} />;
  async function run(fn) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function restartRegistration(){
    if(busy)return;
    await run(async()=>{
      // Cancel only a server-bound draft, never an existing verified account.
      await send('/auth/register/cancel');
      sessionStorage.removeItem(storageKey);
      setPending(null);setForm({phone_country:'RO'});setUsernameEdited(false);
      setChallenge(null);setPasskeyOptions(null);setPasskeySignup(false);
      setSocialPending(null);setSocialNotice('');setDone(false);setError('');
      navigate('/register?next='+encodeURIComponent(safeNext(returnTo)),{replace:true});
    });
  }
  function signed(result, justRegistered = false) {
    sessionStorage.removeItem(storageKey);
    accept(result);
    if (justRegistered) {
      // Invitation completion takes priority over device notification enrollment.
      // Push setup remains available in Account after the guest joins the bill.
      const invited = invitedBillDestination(returnTo);
      if (invited) {
        sessionStorage.removeItem('pruvs-next');
        navigate(invited, { replace: true });
        return;
      }
      // Device push is optional and configured in Account, never part of verification.
      sessionStorage.removeItem('pruvs-next');
      navigate(safeNext(returnTo), { replace: true });
      return;
    }
    // Keep the original invitation route rather than taking the user Home.
    // safeNext refuses external and protocol-relative destinations.
    navigate(invitedBillDestination(returnTo) || safeNext(returnTo), { replace: true });
  }
  function chooseLoginMethod(provider) {
    if (!socialProviders.data?.providers?.some(p => p.id === provider && p.enabled === true)) return;
    window.location.assign('/api/v1/auth/social/'+encodeURIComponent(provider)+'/start?mode=login&next='+
      encodeURIComponent(safeNext(returnTo)));
  }
  async function submit(e) {
    e.preventDefault();
    // Never fall through to ordinary email/password registration while a
    // social enrollment ticket is loading or has expired.
    if(mode==='register' && params.get('social')==='pending' && !socialPending){
      setError(language==='ro'?'Reîncepe autentificarea cu furnizorul ales.':'Restart sign-in with your chosen provider.');
      return;
    }
    await run(async () => {
      if (mode === 'login') {
        signed(await send('/auth/login', {
          identifier: form.identifier,
          password: form.password
        }));
        return;
      }
      if (mode === 'register') {
        if (passkeySignup) {
          if (challenge) {
            const options=await send('/auth/passkey/signup/options',{otp_challenge_id:challenge.challenge_id,code:form.code});
            setPasskeyOptions(options);
          } else {
            const result=await send('/auth/passkey/signup/start',{...form,preferred_language:language,username:usernameEdited?form.username:undefined});
            setChallenge(result);
            if(result.delivery?.sent===false)setError('Email delivery failed. Restart enrollment.');
          }
          return;
        }
        if (socialPending?.can_complete) {
          signed(await send('/auth/social/complete', {
            name:form.name,username:usernameEdited?form.username:undefined,
            phone_number:form.phone_number,
            phone_country:form.phone_country || 'RO',preferred_language:language,
            accepted_terms:form.accepted_terms===true,
            accepted_privacy:form.accepted_privacy===true,
            marketing_opt_in:form.marketing_opt_in===true,
            notifications_opt_in:form.notifications_opt_in===true,
          }), true);
          return;
        }
        if (challenge) signed(await send(
          params.get('social') === 'pending' && socialPending?.requires_email_otp
            ? '/auth/social/complete-email' : '/auth/register/verify', {
          email: challenge.email || form.email,
          code: form.code,
          challenge_id: challenge.challenge_id
        }), true);else {
          // Email verification is independent of browser push support or permission.
          const result = await send('/auth/register', {...form,preferred_language:language,username:usernameEdited?form.username:undefined,notifications_opt_in:form.notifications_opt_in === true});
          setChallenge(result);
          if (result.delivery?.sent === false) setError('Email delivery failed. Check the address and use Resend code.');
        }
      } else {
        if (challenge) {
          await send('/auth/reset/confirm', {
            email: form.email,
            code: form.code,
            password: form.password,
            challenge_id: challenge.challenge_id
          });
          setDone(true);
        } else {
          const result = await send('/auth/reset', {
            email: form.email
          });
          setChallenge(result);
          if (result.delivery?.sent === false) setError('Email delivery failed. Use Resend code to try again.');
        }
      }
    });
  }
  async function sendExistingCode(){
    await run(async()=>{
      const result=await send('/auth/social/existing/send-code',{email:linkEmail});
      setLinkChallenge(result.challenge_id);setLinkCode('');setLinkNotice(result.message);
    });
  }
  if(mode==='register' && !linkMode && ['paused','invalid'].includes(config?.registration)){
    return <div className="auth-layout"><section className="panel auth-card">
      <Mark kind="register"/><h1>{language==='ro'?'Înscrierile sunt închise temporar':'Registration is paused'}</h1>
      <p>{language==='ro'?'Ai deja cont? Te poți autentifica în continuare.':'Existing accounts can still sign in.'}</p>
      <Link to={'/login?next='+encodeURIComponent(safeNext(returnTo))}>{language==='ro'?'Autentificare':'Sign in'}</Link>
    </section></div>;
  }
  if(linkMode)return <div className="auth-layout">
    <div className="auth-story"><span className="eyebrow">{t("STAY IN CONTROL")}</span><h1>{t("One account. More ways to sign in.")}</h1><p>{t("Keep your existing receipts, shared bills, projects and rewards. Verify your Pruvs email before connecting another sign-in method.")}</p></div>
    <section className="panel auth-card">
      <Mark kind={challenge?"otp":mode}/><h1>{t("Connect to your existing account")}</h1>
      <p className="muted">{t("Confirm the email on your existing Pruvs account to connect")} {({google:'Google',linkedin:'LinkedIn',yahoo:'Yahoo',facebook:'Facebook',tiktok:'TikTok',apple:'Apple',instagram:'Instagram'})[socialPending?.provider]||t('your sign-in provider')}.</p>
      {error&&<Message error={error}/>}
      {socialNotice&&<Message error={socialNotice}/>}
      {linkNotice&&<Message>{linkNotice}</Message>}
      {socialPending&&<form onSubmit={async e=>{e.preventDefault();if(!linkChallenge)return sendExistingCode();await run(async()=>signed(await send('/auth/social/existing/verify-code',{email:linkEmail,code:linkCode,challenge_id:linkChallenge})));}}>
        <label className="field"><span>{t("Existing Pruvs email")}</span><input type="email" autoComplete="email" required maxLength={255} value={linkEmail} readOnly={Boolean(socialPending.email)||Boolean(linkChallenge)} onChange={e=>setLinkEmail(e.target.value)}/></label>
        {linkChallenge&&<label className="field"><span>{t("Email verification code")}</span><input inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}" maxLength={6} value={linkCode} onChange={e=>setLinkCode(e.target.value)}/></label>}
        <button type="submit" className="primary full" disabled={busy}>{busy?t("Please wait…"):linkChallenge?t("Verify and sign in"):t("Send verification code")}<ArrowRight size={17}/></button>
        {linkChallenge&&<button className="text-button" type="button" disabled={busy} onClick={sendExistingCode}>{t("Resend code")}</button>}
        {linkChallenge&&!socialPending.email&&<button className="text-button" type="button" disabled={busy} onClick={()=>{setLinkChallenge(null);setLinkCode('');setLinkNotice('');}}>{t("Change email")}</button>}
      </form>}
      <div className="auth-links"><Link to={'/login?next='+encodeURIComponent(safeNext(returnTo))}>{t("Use your existing sign-in method")}</Link>{socialPending&&!socialPending.existing_only&&<Link to={'/register?social=pending&next='+encodeURIComponent(safeNext(returnTo))}>{t("Create account instead")}</Link>}</div>
    </section></div>;
  return <div className="auth-layout"><div className="paper-auth" aria-hidden="true"><span className={'cutout '+(mode==='login'?'key':'friends')}/></div>
 <section className="panel auth-card"><Mark kind={challenge?"otp":mode}/><h1>{mode === 'register' ? t("Create your account") : mode === 'reset' ? t("Reset your password") : t("Welcome back")}</h1><p className="muted">{challenge ? t("Enter the code sent to your email.") : mode === 'login' ? null : t("Use an email address you can verify.")}</p>
 {error && <Message error={error} />}
 {mode==='register'&&passkeySignup&&error&&<button type="button" className="secondary full" disabled={busy} onClick={()=>{setChallenge(null);setPasskeyOptions(null);setPasskeySignup(false);setError('');}}>{language==='ro'?'Continuă cu email și parolă':'Continue with email and password'}</button>}
 {socialNotice && <Message error={socialNotice}/>}
 {mode==='register'&&config?.registration==='invite'&&!challenge&&<p role="status">{language==='ro'?'Folosește adresa de e-mail invitată în beta.':'Use the email address invited to the beta.'}</p>}
 {mode==='register'&&params.get('social')==='pending'&&!socialPending&&<div role="status"><p>{socialNotice?(language==='ro'?'Alege din nou serviciul de autentificare.':'Choose your sign-in provider again.'):(language==='ro'?'Verificăm contul ales…':'Checking your selected account…')}</p>{socialNotice&&<Link to={'/login?next='+encodeURIComponent(safeNext(returnTo))}>{language==='ro'?'Reîncepe autentificarea':'Restart sign-in'}</Link>}</div>}
 {params.get('social_error') && <Message error={params.get('social_error')==='existing_account'?'An account already exists. Sign in using your existing method, then connect the provider in Account.':`${({google:'Google',linkedin:'LinkedIn',yahoo:'Yahoo',facebook:'Facebook',tiktok:'TikTok'})[params.get('provider')]||'Social'} sign-in did not complete. Please try again or use another sign-in method.`}/>}
 {mode==='register'&&socialPending&&<p><Link to={'/login?social=link&next='+encodeURIComponent(safeNext(returnTo))}>{t("Already have a Pruvs account? Verify your email to connect this provider.")}</Link></p>}
 {socialPending?.can_complete && <Message>{t("Verified")} {socialPending.provider} {t("email:")} {socialPending.email}{t(". Complete your Pruvs profile below.")}</Message>}
 {socialPending?.requires_email_otp && <Message>
  {socialPending.provider} {t("does not provide a verified email. Complete the usual email and password registration below, then verify the email code to link your social identity.")} </Message>}
 {mode==='register' && config?.passkey_signup && !challenge && !socialPending && <button type="button" className="secondary full" disabled={busy} onClick={()=>{setPasskeySignup(v=>!v);setError('');}}><Fingerprint size={18}/>{passkeySignup?'Use password instead':'Create account with a passkey'}</button>}
 {passkeyOptions ? <button className="primary full" disabled={busy} onClick={()=>run(async()=>{const c=await credential(passkeyOptions.options,true);signed(await send('/auth/passkey/signup/finish',{otp_challenge_id:challenge.challenge_id,challenge_id:passkeyOptions.challenge_id,credential:c}),true);})}>{t("Create passkey and activate account")}</button> : done ? <Message>{t("Password updated.")} <Link to="/login">{t("Sign in")}</Link></Message> : <form onSubmit={submit}>
 {!challenge && mode === 'login' && <>{input('identifier', t("Username or email"))}{input('password', t("Password"), 'password')}</>}
 {!challenge && mode === 'register' && <>{input('name', t("Full name"))}{input('username', t("Username"))}<p className="muted">{t('Suggested from your full name. You can change it. If already taken, Pruvs adds a number.')}</p>{!socialPending?.can_complete && input('email', t("Email"), 'email')}{<PhoneNumberField phone={form.phone_number || ''} country={form.phone_country || 'RO'} onPhoneChange={value=>set('phone_number',value)} onCountryChange={value=>{set('phone_country',value); if(value==='RO') chooseLanguage?.('ro')}} />}{!socialPending?.can_complete && !passkeySignup && input('password', t("Password"), 'password')}<Check label={<span>{t("I accept the")} <Link to="/terms" target="_blank">{t("Terms")}</Link></span>} required checked={!!form.accepted_terms} onChange={e => set('accepted_terms', e.target.checked)} /><Check label={<span>{t("I accept the")} <Link to="/privacy" target="_blank">{t("Privacy Notice")}</Link></span>} required checked={!!form.accepted_privacy} onChange={e => set('accepted_privacy', e.target.checked)} /><Check label={t('Receive bill and payment notifications (optional)')} checked={!!form.notifications_opt_in} onChange={e => set('notifications_opt_in', e.target.checked)} /><p className="muted">{t('You can read bill activity in Inbox. Enable device push alerts later in Account, if your browser supports them.')}</p></>}
 {!challenge && mode === 'reset' && input('email', t("Verified email"), 'email')}
 {challenge && <>{input('code', t("Email verification code"))}{mode === 'reset' && input('password', t("New password"), 'password')}</>}
 <button className="primary full" disabled={busy||(mode==='register'&&params.get('social')==='pending'&&!socialPending)}>{busy ? t("Please wait…") : challenge ? t("Confirm") : mode === 'login' ? t("Sign in") : mode === 'register' ? t("Create account") : t("Send reset code")}<ArrowRight size={17} /></button>
 </form>}
 {(mode==='login' || (mode==='register' && params.get('social') !== 'pending')) &&
    <LoginMethodGrid enabledProviders={Object.fromEntries((socialProviders.data?.providers||[]).map(p=>[p.id,p.enabled===true]))}
      disabled={busy} onChoose={chooseLoginMethod} />}

 {challenge && passkeySignup && <button className="text-button" disabled={busy} onClick={()=>{setChallenge(null);setPasskeyOptions(null);setError('');}}>{t("Restart passkey enrollment")}</button>}
 {challenge && !passkeySignup && <button className="text-button" disabled={busy} onClick={() => run(async () => {
        const r = await send(mode === 'register' ? '/auth/register/resend' : '/auth/reset', {
          email: form.email
        });
        setChallenge({
          ...challenge,
          ...r
        });
        if (r.delivery?.sent === false) throw new Error('Email delivery failed. Please try again later.');
      })}>{t("Resend code")}</button>}
 {mode === 'login' && config?.passkeys && <button className="secondary full" disabled={busy} onClick={() => run(async () => {
        const start = await send('/auth/passkey/options');
        const c = await credential(start.options);
        signed(await send('/auth/passkey/verify', {
          challenge_id: start.challenge_id,
          credential: c
        }));
      })}><Fingerprint size={18} /> {t("Sign in with a passkey")}</button>}
 {mode==='register'&&<button className="text-button" type="button" disabled={busy} onClick={restartRegistration}>{language==='ro'?'Anulează și începe o înregistrare nouă':'Cancel and start a new registration'}</button>}
 <div className="auth-links">{mode === 'login' ? <><Link to="/reset">{t("Forgot password?")}</Link><Link to={'/register?' + params}>{t("Create account")}</Link></> : <Link to={'/login?' + params}>{t("Back to sign in")}</Link>}</div></section></div>;
}
