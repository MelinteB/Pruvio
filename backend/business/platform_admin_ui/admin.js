'use strict';
let token='',challenge='';
const el=id=>document.getElementById(id);
const status=message=>{el('status').textContent=message;};
function node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;}
function button(text,action){const b=node('button',text);b.type='button';b.onclick=async()=>{b.disabled=true;try{await action();}catch(e){status(e.message);}finally{b.disabled=false;}};return b;}
async function api(path,body){
  const headers={'Accept':'application/json'};if(token)headers.Authorization='Bearer '+token;
  if(body!==undefined)headers['Content-Type']='application/json';
  const r=await fetch('/business-admin/api/'+path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',credentials:'omit'});
  const data=await r.json().catch(()=>({}));
  if(!r.ok){if(r.status===401&&token){signout();}throw Error(typeof data.detail==='string'?data.detail:'Request failed ('+r.status+')');}return data;
}
function signout(){token='';challenge='';el('dashboard').hidden=true;el('workspace').replaceChildren();el('logout').hidden=true;el('login').hidden=false;el('credentials').hidden=false;el('verification').hidden=true;el('credentials').reset();el('verification').reset();history.replaceState(null,'','/business-admin/login');}
el('logout').onclick=()=>{signout();status('Signed out');};
el('credentials').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const b=f.querySelector('button');b.disabled=true;try{
 const d=await api('login',Object.fromEntries(new FormData(f)));challenge=d.challenge;f.reset();f.hidden=true;el('verification').hidden=false;status('Check your email for the code.');
}catch(err){status(err.message);}finally{b.disabled=false;}};
el('verification').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const b=f.querySelector('button');b.disabled=true;try{
 const d=await api('verify',{challenge,code:new FormData(f).get('code')});token=d.access_token;challenge='';f.reset();el('login').hidden=true;el('dashboard').hidden=false;el('logout').hidden=false;history.replaceState(null,'','/business-admin');await view('users');
}catch(err){status(err.message);}finally{b.disabled=false;}};
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>view(b.dataset.view).catch(e=>status(e.message));
async function view(name){const w=el('workspace');w.replaceChildren();status('');
 if(name==='users'){w.append(node('h2','User management'));const q=node('input');q.placeholder='Search email or merchant';q.setAttribute('aria-label','Search users');const results=node('div');let current=0;async function load(){const seq=++current;const data=await api('users?q='+encodeURIComponent(q.value));if(seq!==current||!results.isConnected)return;results.replaceChildren();for(const u of data){const a=node('article');a.append(node('strong',u.email),node('p',u.merchant+' · '+u.merchant_role+' · '+(u.active?'Active':'Inactive')+' · '+(u.platform_admin?'Platform admin':'No platform role')));if(u.active){a.append(button(u.platform_admin?'Revoke platform role':'Grant platform role',async()=>{if(!confirm('Confirm platform role change for '+u.email+'?'))return;await api('users/'+encodeURIComponent(u.id)+'/'+(u.platform_admin?'revoke':'grant'),{confirm:u.id});await load();}));}results.append(a);}}w.append(q,button('Search',load),results);await load();return;}
 if(name==='ai-scripts'){w.append(node('h2','Default campaign scripts'));const data=await api('ai-scripts');if(!token)return;w.append(node('p','Merchant-specific scripts take precedence. Publish only reviewed content.'));const lang=node('select');for(const code of ['en','ro']){const o=node('option',code.toUpperCase());o.value=code;lang.append(o);}const input=node('textarea');input.maxLength=4000;input.value=data.default;input.setAttribute('aria-label','Campaign script');w.append(lang,input,button('Save draft',async()=>{await api('ai-scripts',{language:lang.value,script:input.value});await view('ai-scripts');}));for(const v of data.versions){const a=node('article');a.append(node('strong',v.language.toUpperCase()+' · '+(v.published?'Published':'Revision')),node('pre',v.script),button('Load into editor',()=>{lang.value=v.language;input.value=v.script;}));if(!v.published)a.append(button('Publish / restore',async()=>{if(!confirm('Publish this script revision?'))return;await api('ai-scripts/publish',{language:v.language,version:v.id,confirm:true});await view('ai-scripts');}));w.append(a);}return;}
 if(name==='billing'){w.append(node('h2','Subscription catalogs'),node('p','Read-only catalog preview. No subscription terms can be changed here.'));const data=await api('billing');for(const app of ['core','business']){w.append(node('h3',app.toUpperCase()+' · '+data[app].mode));for(const p of Object.values(data[app].plans)){const a=node('article');a.append(node('strong',p.name||p.key),node('p',(p.price_minor/100).toFixed(2)+' '+p.currency.toUpperCase()+' / '+(p.interval||'month')),node('pre',JSON.stringify(p,null,2)));w.append(a);}}return;}
 if(name==='audit'){w.append(node('h2','Administration audit'));for(const a of await api('audit'))w.append(node('article',a.created_at+' · '+a.action+' · '+a.actor_staff_id+' → '+a.target_id));}
}
signout();