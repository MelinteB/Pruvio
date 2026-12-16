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
const adapter=path.join(root,'src/android-native-preview.js');
fs.copyFileSync(path.join(here,'native/mobile-viewport.css'),path.join(root,'src/mobile-viewport.css'));
fs.copyFileSync(path.join(here,'native/android-native-preview.js'),adapter);
fs.writeFileSync(entry,fs.readFileSync(entry,'utf8').replace("import './panorama.css';","import './panorama.css';\nimport './mobile-viewport.css';")+"\nimport './android-native-preview.js';\n");
// Prevent browser-only service workers and unsupported authentication/paid checkout.
overlay('main.jsx',"if ('serviceWorker' in navigator) navigator.serviceWorker.register", "if (false && 'serviceWorker' in navigator) navigator.serviceWorker.register");
overlay('main.jsx',"if ('serviceWorker' in navigator) {", "if (false && 'serviceWorker' in navigator) {");
overlay('Notifications.jsx',"supported = window.isSecureContext", "supported = false && window.isSecureContext");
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
 if(path==='/config')return {...data,nativeBrowserLogin:data.passkeys===true,passkeys:false,passkey_signup:false};
 // Preserve the server's provider status; the sign-in screen explains compatibility errors.
 if(path==='/auth/social/providers')return {...data,providers:Array.isArray(data.providers)?data.providers:[]};
 return data;`);
// Account linking needs its own authenticated web session. Do not send a
// native session or link flow to the external browser.
overlay('Auth.jsx','<section className="panel auth-card"><Mark kind={challenge?',`<section className="panel auth-card">${environment==='staging'?"<small>{language==='ro'?'Mediu de test · Folosește un cont de test':'Staging · Use a test account'}</small>":""}<Mark kind={challenge?`);
overlay('Account.jsx','providers={socialProviders.data?.providers || []}','providers={[]}');
overlay('Auth.jsx',"  const [linkEmail,setLinkEmail]=useState('');","  const [mobileEmail,setMobileEmail]=useState('');\n  const [linkEmail,setLinkEmail]=useState('');");
overlay('Auth.jsx',"{(mode==='login' || (mode==='register' && params.get('social') !== 'pending')) &&",`{(mode==='login'||mode==='register')&&socialProviders.data?.mobile_return===2&&<label className="field"><span>{language==='ro'?'Adresa contului Pruvs pentru autentificare socială':'Pruvs account email for social sign-in'}</span><input type="email" autoComplete="email" value={mobileEmail} placeholder={form.identifier?.includes('@')?form.identifier:form.email||''} disabled={busy} onChange={e=>setMobileEmail(e.target.value)}/><small>{language==='ro'?'Autentificarea se finalizează numai pentru acest cont.':'Sign-in will complete only for this account.'}</small></label>}
 {(mode==='login' || (mode==='register' && params.get('social') !== 'pending')) &&`);
overlay('Auth.jsx','  const socialProviders = useLoad(() => request(\'/auth/social/providers\'), []);',`  const socialProviders = useLoad(() => request('/auth/social/providers'), []);
  const [refreshingProviders,setRefreshingProviders]=useState(false);
  async function refreshProviders(){
    if(refreshingProviders)return;
    setRefreshingProviders(true);
    try{await socialProviders.reload();}finally{setRefreshingProviders(false)}
  }
  useEffect(()=>{
    const reload=()=>{socialProviders.reload().catch(()=>{})};
    window.addEventListener('online',reload);
    return()=>window.removeEventListener('online',reload);
  },[]);`);
overlay('Auth.jsx','    <LoginMethodGrid enabledProviders={Object.fromEntries((socialProviders.data?.providers||[]).map(p=>[p.id,p.enabled===true]))}',`    <>
    {socialProviders.loading||refreshingProviders?<p role="status">{language==='ro'?'Se încarcă serviciile de autentificare…':'Loading sign-in services…'}</p>:socialProviders.error||socialProviders.data?.mobile_return!==2||!socialProviders.data?.providers?.some(p=>p.enabled===true)?<div className="panel"><p role="status">{language==='ro'?'Serviciile externe nu sunt disponibile momentan. Poți folosi emailul și parola.':'External sign-in is currently unavailable. You can still use email and password.'}</p><button className="secondary full" type="button" disabled={busy||refreshingProviders} onClick={refreshProviders}>{language==='ro'?'Reîncearcă':'Retry sign-in services'}</button></div>:null}
    <LoginMethodGrid enabledProviders={Object.fromEntries((socialProviders.data?.providers||[]).map(p=>[p.id,socialProviders.data.mobile_return===2&&p.enabled===true]))}`);
overlay('Auth.jsx','      disabled={busy} onChoose={chooseLoginMethod} />}','      disabled={busy||refreshingProviders} onChoose={chooseLoginMethod} /></>}');
overlay('Auth.jsx',"import LoginMethodGrid from './LoginMethodGrid';", `import LoginMethodGrid from './LoginMethodGrid';
import {registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
import {signIn} from './native-sign-in.mjs';
const mobileApp=registerPlugin('App'),mobileBrowser=registerPlugin('Browser');`);
overlay('Auth.jsx',`    window.location.assign('/api/v1/auth/social/'+encodeURIComponent(provider)+'/start?mode=login&next='+
      encodeURIComponent(safeNext(returnTo)));`,`    return startMobileLogin(provider);
  }
  function startMobileLogin(provider){
    if(busy)return;
    if(socialProviders.data?.mobile_return!==2){setError(language==='ro'?'Autentificarea socială necesită o actualizare. Încearcă din nou.':'Secure sign-in is unavailable. Refresh sign-in services or update Pruvs.');return;}
    const expectedEmail=(mobileEmail||form.identifier||form.email||'').trim();
    if(!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(expectedEmail)){setError(language==='ro'?'Introdu adresa contului Pruvs înainte de autentificare.':'Enter your Pruvs account email before choosing a sign-in service.');return;}
    return run(async()=>signed(await signIn({App:mobileApp,Browser:mobileBrowser,request,send,provider,language,expectedEmail,origin:${JSON.stringify(origin)}})));`);
overlay('Auth.jsx', " {mode === 'login' && config?.passkeys &&", ` {mode==='login' && config?.nativeBrowserLogin && socialProviders.data?.mobile_return===2 &&
    <button className="secondary full" type="button" disabled={busy} onClick={()=>startMobileLogin('browser')}>
      <Fingerprint size={18}/>{language==='ro'?'Cheie de acces sau autentificare în browser':'Passkey or browser sign-in'}
    </button>}
 {mode === 'login' && config?.passkeys &&`);
overlay('Membership.jsx',"const available=membership?.payment_available===true;","const available=false; // Android preview: Play Billing not yet integrated.");
overlay('Membership.jsx',"paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)","false&&paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)");
const membershipFile=path.join(root,'src/Membership.jsx');
const membership=fs.readFileSync(membershipFile,'utf8');
const stripe='<StripeStatus billing={billing} available={available} plans={plans}/>';
if(membership.split(stripe).length!==3)throw new Error('Review membership overlay');
fs.writeFileSync(membershipFile,membership.replaceAll(stripe,"<Message>{language==='ro'?'Platile pentru abonamente nu sunt disponibile in aceasta versiune Android de test.':'Subscription payments are unavailable in this Android test release.'}</Message>"));
// A broken creative must fail quickly into the compact card instead of leaving a blank poster.
overlay('PromotionsPreview.jsx','window.setTimeout(()=>setFailed(true),12000)','window.setTimeout(()=>setFailed(true),6000)');
for(const file of [adapter,path.join(here,'native/MainActivity.java')]){
  fs.writeFileSync(file,fs.readFileSync(file,'utf8').replaceAll('pruvs.io',stage));
}
execFileSync('npm',['run','build'],{cwd:root,stdio:'inherit',env:{...process.env,VITE_PRUVS_LOYALTY_UI_ENABLED:'true',VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED:'true'}});
const out=path.join(here,'www');
fs.rmSync(out,{recursive:true,force:true});
fs.cpSync(path.join(root,'dist'),out,{recursive:true});
fs.writeFileSync(path.join(out,'mobile-environment.json'),JSON.stringify({environment,origin,version:'1.0.7'},null,2));
const manifest=JSON.parse(fs.readFileSync(path.join(out,'build-manifest.json'),'utf8'));
if(!manifest.version)throw new Error('Missing Core release');
console.log('Packaged Pruvs Core '+manifest.version+' from shared source.');
