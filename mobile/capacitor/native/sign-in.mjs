// All OAuth credentials and passkey prompts stay on the HTTPS site.
// Only an opaque, single-use return code may cross the app URL handler.
const apps=new Set(['io.pruvs.core','io.pruvs.core.qa']);
const providers=new Set(['google','linkedin','yahoo','facebook','tiktok','instagram','apple']);
const statePattern=/^[0-9a-f]{64}$/;
const secretPattern=/^[A-Za-z0-9_-]{43}$/;
const defaultOrigin='https://pruvs-core-staging.onrender.com';
const origins=new Set(['https://pruvs.io',defaultOrigin]);

export function browserUrl(provider,state,app,origin=defaultOrigin){
  if(!origins.has(origin))throw Error('Invalid sign-in environment');
  if(!apps.has(app)||!statePattern.test(state))throw Error('Invalid sign-in request');
  const next='/mobile-return?'+new URLSearchParams({state,app});
  if(provider==='browser')return origin+'/login?'+new URLSearchParams({next});
  if(!providers.has(provider))throw Error('Unsupported provider');
  return origin+'/api/v1/auth/social/'+provider+'/start?'+new URLSearchParams({mode:'login',next});
}

export function callbackCode(raw,app,state){
  if(!apps.has(app)||!statePattern.test(state)||typeof raw!=='string')return null;
  const prefix=app+'://auth/complete#';
  if(!raw.startsWith(prefix)||raw.length>250)return null;
  const fields=new URLSearchParams(raw.slice(prefix.length));
  if([...fields.keys()].length!==2||fields.get('state')!==state)return null;
  const code=fields.get('code');
  return secretPattern.test(code||'')?code:null;
}

export const normalizeEmail=value=>String(value||'').trim().toLowerCase();
export async function signIn({App,Browser,request,send,provider,language,expectedEmail,origin=defaultOrigin}){
  const email=normalizeEmail(expectedEmail);
  if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))throw Error(language==='ro'?'Introdu adresa contului Pruvs.':'Enter your Pruvs account email.');
  const failed=language==='ro'?'Autentificarea nu s-a încheiat. Încearcă din nou.':'Sign-in did not finish. Please try again.';
  const handles=[];
  let timeout,cancel;
  try{
    const {id}=await App.getInfo();
    const {state,verifier}=await send('/mobile/begin-verified',{email});
    if(!secretPattern.test(verifier||''))throw Error();
    const url=browserUrl(provider,state,id,origin);
    let resolve;
    const returned=new Promise(done=>{resolve=done});
    handles.push(await App.addListener('appUrlOpen',event=>{
      const code=callbackCode(event.url,id,state);
      if(code){clearTimeout(cancel);resolve(code);}
    }));
    handles.push(await Browser.addListener('browserFinished',()=>{
      cancel=setTimeout(()=>resolve(null),3000);
    }));
    timeout=setTimeout(()=>resolve(null),600000);
    await Browser.open({url});
    // Recover a callback delivered as an OS launch intent, rather than a live listener event.
    if(typeof App.getLaunchUrl==='function'){
      const launch=await App.getLaunchUrl().catch(()=>null);
      const launchCode=callbackCode(launch?.url,id,state);
      if(launchCode)resolve(launchCode);
    }
    const code=await returned;
    if(!code)throw Error();
    await Browser.close().catch(()=>{});
    const result=await send('/mobile/exchange',{state,verifier,code});
    // Verify that the native cookie jar retained the HttpOnly session before
    // accepting the identity or restoring an invitation.
    const session=await request('/me');
    if(!session?.user?.id||session.user.id!==result?.user?.id||!session.csrf||session.csrf!==result.csrf)throw Error();
    if(normalizeEmail(session.user.email)!==email){
      // Defense in depth: the server must reject a mismatch before issuance.
      // Revoke any unexpected session instead of accepting it in the UI.
      await request('/auth/logout',{method:'POST',body:'{}',headers:{'X-CSRF-Token':session.csrf,'X-Pruvs-User':String(session.user.id)}}).catch(()=>{});
      throw Error(failed);
    }
    return session;
  }catch{throw Error(failed)}
  finally{
    clearTimeout(timeout);clearTimeout(cancel);
    await Browser.close().catch(()=>{});
    await Promise.allSettled(handles.map(h=>h.remove()));
  }
}
