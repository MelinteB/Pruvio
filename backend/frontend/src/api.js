let identity={user:null,csrf:''};
let lastFailureRequestId='';
export function getLastFailureRequestId(){return lastFailureRequestId;}
let generation=0;
function changed(){
 return Object.assign(new Error('Session changed. Reopen this page.'),{name:'AbortError',code:'session_changed'});
}
export function setIdentity(value){
 const next=value||{user:null,csrf:''};
 const switched=identity.user?.id!==next.user?.id||identity.csrf!==next.csrf;
 if(switched){generation++;lastFailureRequestId=''}
 inFlight.clear();
 identity=next;
 return switched;
}
async function scopedRequest(path,options){
 const started=generation;
 try{
  return await performRequest(path,options);
 }finally{
  if(started!==generation&&path!=='/config')throw changed();
 }
}
export function headers(){return {'X-Pruvs-Client':'react','X-CSRF-Token':identity.csrf||'','X-Pruvs-User':String(identity.user?.id||'')};}
function responseErrorMessage(data,fallback){
 const detail=data?.detail;
 if(typeof detail==='string'&&detail.trim())return detail;
 if(Array.isArray(detail)){
  const messages=detail.map(item=>{
   const text=item?.msg||item?.message;
   const field=Array.isArray(item?.loc)?item.loc.filter(part=>part!=='body').join('.'):'' ;
   return text?(field?`${field}: ${text}`:text):'';
  }).filter(Boolean);
  if(messages.length)return messages.join(' · ');
 }
 if(detail&&typeof detail.message==='string'&&detail.message.trim())return detail.message;
 if(typeof data?.message==='string'&&data.message.trim())return data.message;
 return fallback;
}
// Coalesce simultaneous identical read requests. No response survives completion,
// account changes or writes. Never share a cancellable request or voucher credentials.
const inFlight=new Map();
export function request(path,options={}){
 const read=(!options.method||options.method==='GET');
 if(!read)inFlight.clear();
 if(!read||Object.keys(options).length||!/^\/(home-activity|bill-management|history|loyalty\/promotions|expenses\/companies|commerce\/status)(?:\?|$)/.test(path))
   return scopedRequest(path,options);
 const key=identity.user?.id+' '+path;
 if(!inFlight.has(key)){
   const pending=scopedRequest(path,options).finally(()=>{
     if(inFlight.get(key)===pending)inFlight.delete(key);
   });
   inFlight.set(key,pending);
 }
 return inFlight.get(key);
}
async function performRequest(path,options){
 const started=generation;
 const response=await fetch(path.startsWith('/notifications-api')?path:'/api/v1'+path,{credentials:'same-origin',cache:'no-store',...options,headers:{...headers(),...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...options.headers}});
 if(!response.ok){let data;try{data=await response.json()}catch{};const detail=data?.detail;const e=new Error(responseErrorMessage(data,'Request failed. Please try again.'));e.status=response.status;e.code=detail?.code;e.detail=detail;e.requestId=response.headers.get('X-Pruvs-Request-ID')||'';if(started===generation&&e.requestId)lastFailureRequestId=e.requestId;throw e;}
 return response.status===204?null:response.json();
}
export const send=(path,data={},method='POST',extra={})=>request(path,{...extra,method,body:JSON.stringify(data)});
// Retry once, only for the explicit pre-admission response from Core.
// Lost responses, service errors and timeouts may already have saved a receipt.
export async function uploadFile(file,onProgress,signal,extra={}){
 const owner=identity.user?.id, started=generation;
 if(extra.ownerId!=null&&String(owner)!==String(extra.ownerId))throw changed();
 const sameSession=()=>extra.canRetry?.()!==false&&generation===started;
 const cancel=()=>new Error(extra.ro?'Încărcare anulată.':'Upload cancelled.');
 if(signal?.aborted)throw cancel();
 try{return await uploadOnce(file,onProgress,signal,extra)}
 catch(e){
  if(!e.retryDelay||!owner||!sameSession()||signal?.aborted)throw e;
  const seconds=e.retryDelay+Math.floor(Math.random()*4);
  extra.onWait?.(seconds);
  try{
   await new Promise((resolve,reject)=>{
    const stop=()=>{clearTimeout(timer);reject(cancel())};
    const timer=setTimeout(()=>{signal?.removeEventListener('abort',stop);resolve()},seconds*1000);
    if(signal?.aborted)stop();
    else signal?.addEventListener('abort',stop,{once:true});
   });
   if(!sameSession()||signal?.aborted)throw cancel();
   onProgress(0);
  }finally{extra.onWait?.(0)}
  return uploadOnce(file,onProgress,signal,extra);
 }
}

function uploadOnce(file,onProgress,signal,extra){
 inFlight.clear();
 return new Promise((resolve,reject)=>{
  const started=generation;
  const xhr=new XMLHttpRequest();
  const abort=()=>xhr.abort();
  const done=(fn,value)=>{signal?.removeEventListener('abort',abort);fn(value)};
  const unknown=()=>done(reject,new Error(extra.ro?
   'Nu am primit confirmarea. Verifică istoricul înainte de a reîncerca.':
   'No confirmation received. Check History before trying again.'));
  xhr.open('POST','/api/v1/receipts/upload');
  xhr.timeout=180000;
  for(const [k,v]of Object.entries(headers()))xhr.setRequestHeader(k,v);
  xhr.setRequestHeader('X-Pruvs-Use-Credits',extra.useCredits?'true':'false');
  if(extra.guidedReview)xhr.setRequestHeader('X-Pruvs-Receipt-Review','1');
  if(extra.groupId)xhr.setRequestHeader('X-Pruvs-Group-ID',String(extra.groupId));
  xhr.upload.onprogress=e=>{if(e.lengthComputable)onProgress(Math.min(99,Math.floor(100*e.loaded/e.total)))};
  xhr.upload.onload=()=>onProgress(100);
  xhr.onload=()=>{
   if(started!==generation)return done(reject,changed());
   let d;try{d=JSON.parse(xhr.responseText)}catch{}
   if(xhr.status>=200&&xhr.status<300){
    if(!d||typeof d!=='object')return unknown();
    inFlight.clear();
    return done(resolve,d);
   }
   if(!xhr.status)return unknown();
   const detail=d?.detail;
   const e=new Error(responseErrorMessage(d,'Upload failed.'));
   e.status=xhr.status;e.code=detail?.code;e.detail=detail;
   e.requestId=xhr.getResponseHeader('X-Pruvs-Request-ID')||'';
   if(e.requestId)lastFailureRequestId=e.requestId;
   if(e.status===503&&xhr.getResponseHeader('X-Pruvs-Scan-State')==='not-started'){
    const delay=Number(xhr.getResponseHeader('Retry-After'));
    if(Number.isInteger(delay)&&delay>=1&&delay<=30)e.retryDelay=delay;
    e.message=extra.ro?'Serviciul este ocupat. Bonul nu a fost procesat. Reîncearcă în câteva momente.':
     'Scanning is busy. Your receipt was not processed. Please try again shortly.';
   }
   done(reject,e);
  };
  xhr.onerror=xhr.ontimeout=unknown;
  xhr.onabort=()=>done(reject,new Error(extra.ro?'Încărcare anulată. Verifică istoricul înainte de a reîncerca.':
   'Upload cancelled. Processing may continue if the server already received the file.'));
  const body=new FormData();body.append('file',file);
  if(extra.adminLocation)body.append('admin_location',JSON.stringify(extra.adminLocation));
  if(extra.review)body.append('review',JSON.stringify(extra.review));
  signal?.addEventListener('abort',abort,{once:true});
  xhr.send(body);
 });
}
export function safeNext(path){return path?.startsWith('/')&&!path.startsWith('//')&&!path.includes('\\')?path:'/'}
export function money(n,currency='RON'){return `${Number(n||0).toFixed(2)} ${currency}`}
export function date(value){if(!value)return '—';return new Date(value.endsWith('Z')?value:value+'Z').toLocaleString()}
export async function copy(value){await navigator.clipboard.writeText(String(value));}
export function bytes(value){const s=atob(value.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-value.length%4)%4));return Uint8Array.from(s,c=>c.charCodeAt(0));}
function encoded(value){return btoa(String.fromCharCode(...new Uint8Array(value))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=/g,'')}
export async function credential(options,create=false){
 const o=structuredClone(options);o.challenge=bytes(o.challenge);
 if(o.user)o.user.id=bytes(o.user.id);
 for(const key of ['allowCredentials','excludeCredentials'])if(o[key])o[key]=o[key].map(c=>({...c,id:bytes(c.id)}));
 const c=create?await navigator.credentials.create({publicKey:o}):await navigator.credentials.get({publicKey:o});
 if(!c)throw new Error('Passkey operation cancelled.');
 const r={clientDataJSON:encoded(c.response.clientDataJSON)};
 for(const k of ['attestationObject','authenticatorData','signature','userHandle'])if(c.response[k])r[k]=encoded(c.response[k]);
 if(c.response.getTransports)r.transports=c.response.getTransports();
 return {id:c.id,rawId:encoded(c.rawId),type:c.type,response:r,clientExtensionResults:c.getClientExtensionResults()};
}
