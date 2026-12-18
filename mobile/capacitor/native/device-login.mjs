const root='/mobile/biometric/';
const last='pruvs-last-device-user';
const key=id=>'pruvs-signin-device:'+id;
export function deviceFor(id=localStorage.getItem(last)){
 const device=id&&localStorage.getItem(key(id));
 return /^[a-f0-9]{64}$/.test(device||'')?device:null;
}
export function remember(id){
 if(id&&deviceFor(id))localStorage.setItem(last,String(id));
 else localStorage.removeItem(last);
}
async function remove(id,plugin){
 const device=deviceFor(id);
 if(device)await plugin.forget({device});
 localStorage.removeItem(key(id));
 localStorage.removeItem('pruvs-biometric-lock:'+id);
 if(localStorage.getItem(last)===String(id))localStorage.removeItem(last);
}
export async function enrollDevice(id,plugin,send,reason){
 const device=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,'0')).join('');
 const {nonce}=await send(root+'setup',{device});
 try{
  const {signature,public_key}=await plugin.authenticate({action:'enroll',device,nonce,reason});
  const result=await send(root+'enroll',{device,nonce,signature,public_key});
  if(!result?.enabled)throw Error('Fingerprint setup failed.');
  localStorage.setItem(key(id),device);
  localStorage.setItem('pruvs-biometric-lock:'+id,'1');
  remember(id);
 }catch(e){
  await plugin.forget({device}).catch(()=>{});
  throw e;
 }
}
export async function disableDevice(id,plugin,send){
 const device=deviceFor(id);
 if(device)await send(root+'disable',{device});
 await remove(id,plugin);
}
export async function loginDevice(plugin,send,request,reason){
 const id=localStorage.getItem(last),device=deviceFor(id);
 if(!device)throw Error('Sign in again.');
 try{
  const {nonce}=await send(root+'challenge',{device});
  const {signature}=await plugin.authenticate({action:'login',device,nonce,reason});
  const result=await send(root+'login',{device,nonce,signature});
  const session=await request('/me');
  if(!result?.user?.id||String(result.user.id)!==id||!result.csrf||result.csrf!==session?.csrf||session.user?.id!==result.user.id)
   throw Error('Could not confirm your account. Sign in again.');
  return session;
 }catch(e){
  if(e?.status===401||e?.code==='invalid_key')await remove(id,plugin).catch(()=>{});
  throw e;
 }
}
