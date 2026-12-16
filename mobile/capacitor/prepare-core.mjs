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
execFileSync('npm',['run','build'],{cwd:root,stdio:'inherit',env:{...process.env,VITE_PRUVS_LOYALTY_UI_ENABLED:'true',VITE_PRUVS_CORE_V7141_PROJECTS_ENABLED:'true'}});
const out=path.join(here,'www');
fs.rmSync(out,{recursive:true,force:true});
fs.cpSync(path.join(root,'dist'),out,{recursive:true});
const manifest=JSON.parse(fs.readFileSync(path.join(out,'build-manifest.json'),'utf8'));
if(!manifest.version)throw new Error('Missing Core release');
console.log('Packaged Pruvs Core '+manifest.version+' from shared source.');
