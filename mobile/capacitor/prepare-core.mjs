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
const ios=process.env.PRUVS_MOBILE_PLATFORM==='ios';
const adapter=path.join(root,'src/android-native-preview.js');
fs.copyFileSync(path.join(here,ios?'native/ios-native-preview.js':'native/android-native-preview.js'),adapter);
fs.writeFileSync(entry,"import './android-native-preview.js';\n"+fs.readFileSync(entry,'utf8'));
// Prevent browser-only service workers and unsupported authentication/paid checkout.
overlay('main.jsx',"if ('serviceWorker' in navigator) navigator.serviceWorker.register", "if (false && 'serviceWorker' in navigator) navigator.serviceWorker.register");
overlay('main.jsx',"if ('serviceWorker' in navigator) {", "if (false && 'serviceWorker' in navigator) {");
overlay('Notifications.jsx',"supported = window.isSecureContext", "supported = false && window.isSecureContext");
overlay('api.js',"async function performRequest(path,options){", `async function performRequest(path,options){
 if (options.method && options.method !== 'GET' && (/^\\/commerce\\/(?:billing|upgrade-request|credits)(?:\\/|$)/.test(path))) throw new Error('Paid plan changes are not available in this Android preview.');
`);
overlay('api.js',"return response.status===204?null:response.json();",`if(response.status===204)return null;
 const data=await response.json();
 if(path==='/config')return {...data,passkeys:false,passkey_signup:false};
 if(path==='/auth/social/providers')return {...data,providers:(data.providers||[]).map(p=>({...p,enabled:false}))};
 return data;`);
overlay('Membership.jsx',"const available=membership?.payment_available===true;","const available=false; // Android preview: Play Billing not yet integrated.");
overlay('Membership.jsx',"paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)","false&&paid&&!active&&!isPaying&&(!available||!item?.stripe_ready)");
const membershipFile=path.join(root,'src/Membership.jsx');
const membership=fs.readFileSync(membershipFile,'utf8');
const stripe='<StripeStatus billing={billing} available={available} plans={plans}/>';
if(membership.split(stripe).length!==3)throw new Error('Review membership overlay');
fs.writeFileSync(membershipFile,membership.replaceAll(stripe,"<Message>{language==='ro'?'Platile pentru abonamente nu sunt disponibile in aceasta versiune Android de test.':'Subscription payments are unavailable in this Android test release.'}</Message>"));
if(ios){
  // The WKWebView local scheme is not an HTTPS origin. Share real public URLs.
  for(const name of ['Bill.jsx','Receipts.jsx','BillProjects.jsx']){
    const p=path.join(root,'src',name);
    const s=fs.readFileSync(p,'utf8');
    fs.writeFileSync(p,s.replaceAll('window.location.origin','"https://pruvs.io"'));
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
const manifest=JSON.parse(fs.readFileSync(path.join(out,'build-manifest.json'),'utf8'));
if(!manifest.version)throw new Error('Missing Core release');
console.log('Packaged Pruvs Core '+manifest.version+' from shared source.');
