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

// The new handoff carries only a state identifier. The verifier and HttpOnly
// binding cookie stay in the initiating app; browser approval is mandatory.
export function callbackState(raw,app,state){
  if(!apps.has(app)||!statePattern.test(state)||typeof raw!=='string')return false;
  const prefix=app+'://auth/complete#';
  if(!raw.startsWith(prefix)||raw.length>160)return false;
  const fields=new URLSearchParams(raw.slice(prefix.length));
  return [...fields.keys()].length===1&&fields.get('state')===state;
}
export async function signIn({App,Browser,request,send,provider,language,origin=defaultOrigin}){
  const failed=language==='ro'?'Autentificarea nu s-a încheiat. Revino în Pruvs și încearcă din nou.':'Sign-in did not finish. Return to Pruvs and try again.';
  const handles=[];
  let timeout,returnTimer,opened=false,inactive=false;
  try{
    const {id}=await App.getInfo();
    const {state,verifier}=await send('/mobile/begin-provider');
    if(!statePattern.test(state||'')||!secretPattern.test(verifier||''))throw Error();
    const url=browserUrl(provider,state,id,origin);
    let resolve;
    const returned=new Promise(done=>{resolve=done});
    const wake=()=>{
      if(!opened)return;
      clearTimeout(returnTimer);
      returnTimer=setTimeout(()=>resolve(true),800);
    };
    handles.push(await App.addListener('appUrlOpen',event=>{
      if(callbackState(event.url,id,state)){clearTimeout(returnTimer);resolve(true);}
    }));
    handles.push(await App.addListener('appStateChange',event=>{
      if(!event.isActive){inactive=true;return;}
      if(inactive)wake();
    }));
    handles.push(await Browser.addListener('browserFinished',wake));
    timeout=setTimeout(()=>resolve(false),600000);
    opened=true;
    await Browser.open({url});
    if(typeof App.getLaunchUrl==='function'){
      const launch=await App.getLaunchUrl().catch(()=>null);
      if(callbackState(launch?.url,id,state))resolve(true);
    }
    if(!await returned)throw Error();
    // Closing a custom tab on Android can be a no-op; the OS callback brings
    // the original activity forward. Manual return uses the same server proof.
    await Browser.close().catch(()=>{});
    let result;
    for(let n=0;n<3;n++){
      result=await send('/mobile/resume',{state,verifier});
      if(!result?.pending)break;
      if(n<2)await new Promise(done=>setTimeout(done,1500));
    }
    if(!result?.user?.id||!result.csrf)throw Error();
    const session=await request('/me');
    if(!session?.user?.id||session.user.id!==result.user.id||!session.csrf||session.csrf!==result.csrf)throw Error();
    return session;
  }catch{throw Error(failed)}
  finally{
    clearTimeout(timeout);clearTimeout(returnTimer);
    await Browser.close().catch(()=>{});
    await Promise.allSettled(handles.map(h=>h.remove()));
  }
}
