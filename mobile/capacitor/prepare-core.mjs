import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const here=path.dirname(fileURLToPath(import.meta.url));
const root=path.resolve(here,'../../backend/frontend');
const overlay=(file,oldText,newText)=>{
  const p=path.join(root,'src',file),s=fs.readFileSync(p,'utf8');
  if(s.split(oldText).length!==2)throw new Error('Review Android overlay: '+file+' / '+oldText);
  fs.writeFileSync(p,s.replace(oldText,newText));
};
// Keep web production source unchanged: this runs only in the disposable Android checkout.
const entry=path.join(root,'src/main.jsx');
const apkVersion='1.0.23';
const environment=process.env.PRUVS_MOBILE_ENV||'staging';
if(!['staging','production'].includes(environment))throw Error('Unsupported mobile environment');
const stage=environment==='production'?'pruvs.io':'pruvs-core-staging.onrender.com';
const origin='https://'+stage;
// Both internal preview workflows must agree on API and browser origin.
for(const config of ['capacitor.config.json','capacitor.ios.config.json']){
  const file=path.join(here,config);
  if(!fs.existsSync(file))continue;
  const data=JSON.parse(fs.readFileSync(file,'utf8'));
  data.server.hostname=stage;
  data.appName=environment==='staging'?'Pruvs Stage':'Pruvs';
  fs.writeFileSync(file,JSON.stringify(data,null,2));
}
fs.copyFileSync(path.join(here,'native/sign-in.mjs'),path.join(root,'src/native-sign-in.mjs'));
fs.copyFileSync(path.join(here,'native/mobile-navigation.mjs'),path.join(root,'src/mobile-navigation.mjs'));

fs.copyFileSync(path.join(here,'native/foreground-location.mjs'),path.join(root,'src/foreground-location.mjs'));
for(const name of ['PromotionsPreview.jsx','Rewards.jsx']){
  const p=path.join(root,'src',name);
  const s=fs.readFileSync(p,'utf8');
  if(!s.includes('navigator.geolocation'))throw Error('Review location overlay: '+name);
  fs.writeFileSync(p,"import {registerPlugin as registerGeoPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';\nimport {makeLocation} from './foreground-location.mjs';\nconst mobileLocation=makeLocation(registerGeoPlugin('Geolocation'));\n"+s.replaceAll('navigator.geolocation','mobileLocation'));
}
overlay('Rewards.jsx','Map preview requires a Google Maps Embed API key','Map preview unavailable');
const ios=process.env.PRUVS_MOBILE_PLATFORM==='ios';
const adapter=path.join(root,'src/android-native-preview.js');
if(ios){
fs.copyFileSync(path.join(here,ios?'native/ios-native-preview.js':'native/android-native-preview.js'),adapter);
fs.copyFileSync(path.join(here,'native/mobile-viewport.css'),path.join(root,'src/mobile-viewport.css'));
fs.writeFileSync(entry,"import './android-native-preview.js';\n"+fs.readFileSync(entry,'utf8').replace("import './panorama.css';","import './panorama.css';\nimport './mobile-viewport.css';"));
}else{
fs.copyFileSync(path.join(here,'native/mobile-viewport.css'),path.join(root,'src/mobile-viewport.css'));
fs.copyFileSync(path.join(here,'native/android-native-preview.js'),adapter);
fs.writeFileSync(entry,fs.readFileSync(entry,'utf8').replace("import './panorama.css';","import './panorama.css';\nimport './mobile-viewport.css';")+"\nimport './android-native-preview.js';\n");
}
// Prevent browser-only service workers and unsupported authentication/paid checkout.
overlay('main.jsx',"if ('serviceWorker' in navigator) navigator.serviceWorker.register", "if (false && 'serviceWorker' in navigator) navigator.serviceWorker.register");
overlay('main.jsx',"if ('serviceWorker' in navigator) {", "if (false && 'serviceWorker' in navigator) {");
fs.copyFileSync(path.join(here,'native/BiometricUnlock.jsx'),path.join(root,'src/BiometricUnlock.jsx'));
fs.copyFileSync(path.join(here,'native/biometric-unlock.mjs'),path.join(root,'src/biometric-unlock.mjs'));
overlay('main.jsx',"import { request, send, setIdentity, safeNext } from './api';","import { request, send, setIdentity, safeNext } from './api';\nimport {BiometricGate} from './BiometricUnlock.jsx';");
overlay('Account.jsx',"import Notifications from './Notifications';","import Notifications from './Notifications';\nimport {BiometricSettings} from './BiometricUnlock.jsx';");
overlay('Account.jsx','description={t("Password and passkeys" )}><Panel','description={t("Password and biometric unlock")}><BiometricSettings/><Panel');
overlay('main.jsx','</React.Fragment>}</div></Context.Provider>;','</React.Fragment>}</div></BiometricGate></Context.Provider>;');
fs.copyFileSync(path.join(here,'native/NativeNotifications.jsx'),path.join(root,'src/NativeNotifications.jsx'));
fs.copyFileSync(path.join(here,'native/notification-route.mjs'),path.join(root,'src/notification-route.mjs'));
overlay('Notifications.jsx','export default function Notifications({ embedded = false }) {','function LegacyNotifications({ embedded = false }) {');
fs.appendFileSync(path.join(root,'src/Notifications.jsx'),"\nexport {default} from './NativeNotifications.jsx';\n");
overlay('main.jsx',"import { request, send, setIdentity, safeNext } from './api';","import { request, send, setIdentity, safeNext } from './api';\nimport {NativeNotificationBridge,clearNativeNotifications} from './NativeNotifications.jsx';");
overlay('main.jsx',"    await send('/auth/logout');","    await send('/auth/logout');\n    await clearNativeNotifications();");
overlay('main.jsx',"}}><div className={user ?", "}}><NativeNotificationBridge/><BiometricGate key={user?.id||\'guest\'}><div className={user ?");
overlay('api.js',"async function performRequest(path,options){", `async function performRequest(path,options){
 if (options.method && options.method !== 'GET' && (/^\\/commerce\\/(?:billing|upgrade-request|credits)(?:\\/|$)/.test(path))) throw new Error('Paid plan changes are not available in this Android preview.');
`);
// Do not leave a cold start spinning indefinitely if the production endpoint is slow.
overlay('api.js'," const response=await fetch(path.startsWith('/notifications-api')?",` // Only startup/capability GETs use this bounded timeout; never abort a write or receipt upload.
 if((!options.method||options.method==='GET')&&!options.signal&&['/me','/config','/auth/social/providers'].includes(path)){
   const controller=new AbortController();
   const timer=setTimeout(()=>controller.abort(),15000);
   try{return await performRequest(path,{...options,signal:controller.signal});}
   finally{clearTimeout(timer);}
 }
 const response=await fetch(path.startsWith('/notifications-api')?`);
overlay('api.js',"return response.status===204?null:response.json();",`if(response.status===204)return null;
 const data=await response.json();
 if(path==='/config')return {...data,nativeBrowserLogin:false,passkeys:false,passkey_signup:false};
 // Preserve the server's provider status; the sign-in screen explains compatibility errors.
 if(path==='/auth/social/providers')return {...data,providers:Array.isArray(data.providers)?data.providers:[]};
 return data;`);
// Account linking needs its own authenticated web session. Do not send a
// native session or link flow to the external browser.
overlay('Auth.jsx','<section className="panel auth-card"><Mark kind={challenge?',`<section className="panel auth-card">${environment==='staging'?"<small>{language==='ro'?'Mediu de test · Folosește un cont de test':'Staging · Use a test account'}</small>":""}<small>Pruvs · ${ios?"iOS":"Android"} ${apkVersion}</small><Mark kind={challenge?`);
overlay('Account.jsx','providers={socialProviders.data?.providers || []}','providers={[]}');
overlay('Account.jsx','<ProfileHeader user={user}/>','<ProfileHeader user={user}/><Link className="secondary" to="/account#account-security">{document.documentElement.lang==="ro"?"Deblocare biometrică":"Biometric unlock"}</Link>');

if(environment==='staging'){
  // Keep the installed Account accessible even if optional staging/native data is malformed.
  fs.copyFileSync(path.join(here,'native/AndroidAccountBoundary.jsx'),path.join(root,'src/AndroidAccountBoundary.jsx'));
  fs.copyFileSync(path.join(here,'native/android-account-recovery.test.jsx'),path.join(root,'src/android-account-recovery.test.jsx'));
  overlay('Account.jsx',"import {BiometricSettings} from './BiometricUnlock.jsx';","import {BiometricSettings} from './BiometricUnlock.jsx';\nimport AndroidAccountBoundary from './AndroidAccountBoundary.jsx';");
  overlay('Account.jsx','const linkedSocials = socials.data?.accounts || [];','const linkedSocials = Array.isArray(socials.data?.accounts) ? socials.data.accounts.filter(a=>a && typeof a.provider==="string") : [];');
  overlay('Account.jsx','!socialProviders.data?.providers?.some(p=>p.enabled===true)','!(Array.isArray(socialProviders.data?.providers)&&socialProviders.data.providers.some(p=>p?.enabled===true))');
  overlay('Account.jsx','const keys = useLoad(() => request(\'/account/passkeys\'), []);','const keys = useLoad(() => Promise.resolve([]), []);');
  overlay('Account.jsx','{open&&<div id={id+\'-content\'} className="v22-account-category-content">{children}</div>}','{open&&<div id={id+\'-content\'} className="v22-account-category-content"><AndroidAccountBoundary section={id}>{children}</AndroidAccountBoundary></div>}');
  overlay('main.jsx','  static getDerivedStateFromError() {','  componentDidCatch(error,info) { if(window.location.pathname==="/account") console.error("[Pruvs Android Account route]",error?.name,info?.componentStack); }\n  static getDerivedStateFromError() {');
}

fs.copyFileSync(path.join(here,'native/device-login.mjs'),path.join(root,'src/device-login.mjs'));
overlay('Auth.jsx','    accept(result);',`    if(result?.user?.id){
      remember(result.user.id);
      sessionStorage.setItem('pruvs-enroll-user',String(result.user.id));
    }
    accept(result);`);
overlay('Auth.jsx',"\n </form>}\n {(mode==='login'",`
 </form>}
 {mode==='login'&&!challenge&&deviceFor()&&<button type="button" className="secondary full" style={{marginTop:12,display:'flex',justifyContent:'center',alignItems:'center',gap:8}} disabled={busy} onClick={()=>run(async()=>{
    const session=await fingerprintLogin(language);
    signed(session);
 })}><Fingerprint size={22}/> {language==='ro'?'Autentificare biometrică':'Sign in with biometrics'}</button>}
 {(mode==='login'`);
overlay('Auth.jsx','  const socialProviders = useLoad(() => request(\'/auth/social/providers\'), []);',`  const socialProviders = useLoad(() => request('/auth/social/providers'), []);
  const [refreshingProviders,setRefreshingProviders]=useState(false);
  const [mobileAttempt,setMobileAttempt]=useState(null);
  async function refreshProviders(){
    if(refreshingProviders)return;
    setRefreshingProviders(true);
    try{await socialProviders.reload();}finally{setRefreshingProviders(false)}
  }
  useEffect(()=>{
    const reload=()=>{socialProviders.reload().catch(()=>{})};
    window.addEventListener('online',reload); window.addEventListener('focus',reload);
    return()=>{window.removeEventListener('online',reload);window.removeEventListener('focus',reload)};
  },[]);`);
overlay('Auth.jsx','    <LoginMethodGrid enabledProviders={Object.fromEntries((socialProviders.data?.providers||[]).map(p=>[p.id,p.enabled===true]))}',`    <>
    {socialProviders.loading||refreshingProviders?<p role="status">{language==='ro'?'Se încarcă serviciile de autentificare…':'Loading sign-in services…'}</p>:socialProviders.error||socialProviders.data?.mobile_direct_return!==4||!socialProviders.data?.native_enrollment||!socialProviders.data?.providers?.some(p=>p.enabled===true)?<div className="panel"><p role="status">{language==='ro'?'Serviciile externe nu sunt disponibile momentan. Poți folosi emailul și parola.':'External sign-in is currently unavailable. You can still use email and password.'}</p><button className="secondary full" type="button" disabled={busy||refreshingProviders} onClick={refreshProviders}>{language==='ro'?'Reîncearcă':'Retry sign-in services'}</button></div>:null}
    {mobileAttempt&&<div className="panel"><button type="button" className="secondary full" onClick={()=>mobileAttempt.abort()}>{language==='ro'?'Anulează autentificarea':'Cancel sign-in'}</button></div>}
    <LoginMethodGrid enabledProviders={Object.fromEntries((socialProviders.data?.providers||[]).map(p=>[p.id,socialProviders.data.mobile_direct_return===4&&socialProviders.data.native_enrollment===true&&p.enabled===true]))}`);
overlay('Auth.jsx','      disabled={busy} onChoose={chooseLoginMethod} />}','      disabled={busy||refreshingProviders} onChoose={chooseLoginMethod} /></>}');
overlay('Auth.jsx',"import LoginMethodGrid from './LoginMethodGrid';", `import LoginMethodGrid from './LoginMethodGrid';
import {registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
import {remember,deviceFor} from './device-login.mjs';
import {fingerprintLogin} from './BiometricUnlock.jsx';
import {signIn} from './native-sign-in.mjs';
const mobileApp=registerPlugin('App'),mobileBrowser=registerPlugin('Browser'),mobileExternal=registerPlugin('AppLauncher'),nativeAuth=registerPlugin('PruvsAuthTab');`);
overlay('Auth.jsx',`    window.location.assign('/api/v1/auth/social/'+encodeURIComponent(provider)+'/start?mode=login&next='+
      encodeURIComponent(safeNext(returnTo)));`,`    return startMobileLogin(provider);
  }
  function startMobileLogin(provider){
    if(busy)return;
    if(socialProviders.data?.mobile_direct_return!==4||!socialProviders.data?.native_enrollment){setError(language==='ro'?'Autentificarea socială necesită o actualizare. Încearcă din nou.':'Secure sign-in is unavailable. Refresh sign-in services or update Pruvs.');return;}
    const controller=new AbortController();
    setMobileAttempt(controller);
    return run(async()=>{
      try{
        const result=await signIn({App:mobileApp,Browser:mobileBrowser,External:mobileExternal,NativeAuth:nativeAuth,request,send,provider,language,origin:${JSON.stringify(origin)},signal:controller.signal,direct:true,nativeEnrollment:true});
        if(result?.enrollment){
          const route=result.enrollment==='link'?'/login?social=link':'/register?social=pending';
          sessionStorage.removeItem('pruvs-pending-register');
          setChallenge(null);setSocialPending(null);setSocialNotice('');
          navigate(route+'&next='+encodeURIComponent(safeNext(returnTo)),{replace:true});
        }else if(result)signed(result);
      }finally{setMobileAttempt(null);}
    });`);
overlay('Membership.jsx',"const available=membership?.payment_available===true;","const available=false; // Android preview: Play Billing not yet integrated.");
overlay('Membership.jsx',"paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)","false&&paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)");
const membershipFile=path.join(root,'src/Membership.jsx');
const membership=fs.readFileSync(membershipFile,'utf8');
const stripe='<StripeStatus billing={billing} available={available} plans={plans}/>';
if(membership.split(stripe).length!==3)throw new Error('Review membership overlay');
fs.writeFileSync(membershipFile,membership.replaceAll(stripe,"<Message>{language==='ro'?'Platile pentru abonamente nu sunt disponibile in aceasta versiune Android de test.':'Subscription payments are unavailable in this Android test release.'}</Message>"));
// A broken creative must fail quickly into the compact card instead of leaving a blank poster.
if(ios){
  // A web reload cannot update an installed native bundle.
  overlay('main.jsx','<ReleaseUpdateBanner />','');
  // The WKWebView local scheme is not an HTTPS origin. Share real public URLs.
  for(const name of ['Bill.jsx','Receipts.jsx','BillProjects.jsx']){
    const p=path.join(root,'src',name);
    const s=fs.readFileSync(p,'utf8');
    fs.writeFileSync(p,s.replaceAll('window.location.origin',JSON.stringify(origin)));
  }
  // Existing authenticated HTTP API is used for conservative visible-screen polling.
  // Never send a WebSocket handshake from the custom local scheme.
  overlay('Bill.jsx','    connect();\n    return () => {',`    const poll=async()=>{if(!active||document.hidden||saving.current)return;
      try{const r=await request('/bills/'+encodeURIComponent(token));if(active&&!saving.current){setData(r);setLive(t('Updated'));}}
      catch(e){if(active){setLive(t('Reconnecting'));if(e.status===401||e.status===403){setData(null);setError(e.message);}}}};
    const polling=setInterval(poll,5000);
    return () => {
      clearInterval(polling);`);
  // Use native HTTP with the existing server session/CSRF checks; no backend allowlist change.
  overlay('api.js','Android preview.', 'iOS preview.');
  const p=path.join(root,'src/Membership.jsx');
  fs.writeFileSync(p,fs.readFileSync(p,'utf8').replaceAll('Android de test','iOS de test').replaceAll('Android test release','iOS test release'));
}
overlay('PromotionsPreview.jsx','window.setTimeout(()=>setFailed(true),12000)','window.setTimeout(()=>setFailed(true),6000)');
for(const file of ios?[adapter]:[adapter,path.join(here,'native/MainActivity.java')]){
  fs.writeFileSync(file,fs.readFileSync(file,'utf8').replaceAll('pruvs.io',stage));
}
if(environment==='staging')execFileSync('npm',['test','--','src/android-account-recovery.test.jsx'],{cwd:root,stdio:'inherit'});
execFileSync('npm',['run','build'],{cwd:root,stdio:'inherit',env:{...process.env,VITE_PRUVS_LOYALTY_UI_ENABLED:'true',VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED:'true'}});
const out=path.join(here,'www');
fs.rmSync(out,{recursive:true,force:true});
fs.cpSync(path.join(root,'dist'),out,{recursive:true});
if(ios){
  const staticRoot=path.resolve(root,'../app/static');
  fs.mkdirSync(path.join(out,'static'),{recursive:true});
  for(const f of fs.readdirSync(staticRoot)){
    if(/\.(png|webp|svg|ico|webmanifest)$/.test(f))fs.copyFileSync(path.join(staticRoot,f),path.join(out,'static',f));
  }
  fs.copyFileSync(path.join(staticRoot,'favicon.ico'),path.join(out,'favicon.ico'));
}
fs.writeFileSync(path.join(out,'mobile-environment.json'),JSON.stringify({environment,origin,version:apkVersion},null,2));
const manifest=JSON.parse(fs.readFileSync(path.join(out,'build-manifest.json'),'utf8'));
if(!manifest.version)throw new Error('Missing Core release');
console.log('Packaged Pruvs Core '+manifest.version+' from shared source.');
