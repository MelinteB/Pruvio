// All OAuth credentials and passkey prompts stay on the HTTPS site.
// Only an opaque, single-use return code may cross the app URL handler.
const apps=new Set(['io.pruvs.core','io.pruvs.core.qa']);
const providers=new Set(['google','linkedin','yahoo','facebook','tiktok','instagram','apple','telegram']);
const statePattern=/^[0-9a-f]{64}$/;
const secretPattern=/^[A-Za-z0-9_-]{43}$/;
const defaultOrigin='https://pruvs-core-staging.onrender.com';
const origins=new Set(['https://pruvs.io',defaultOrigin]);

export function browserUrl(provider,state,app,origin=defaultOrigin,direct=false,authTab=false,nativeEnrollment=false){
  if(!origins.has(origin))throw Error('Invalid sign-in environment');
  if(!apps.has(app)||!statePattern.test(state))throw Error('Invalid sign-in request');
  const next='/mobile-return?'+new URLSearchParams({state,app});
  if(provider==='browser'&&!direct)return origin+'/login?'+new URLSearchParams({next});
  if(!providers.has(provider))throw Error('Unsupported provider');
  return origin+'/api/v1/auth/social/'+provider+'/start?'+new URLSearchParams({mode:'login',next,...(direct?{mobile_direct:'true',...(authTab?{mobile_auth_tab:'true',...(nativeEnrollment?{native_enrollment:'true'}:{})}:{})}:{})});
}

export function callbackCode(raw,app,state){
  if(!apps.has(app)||!statePattern.test(state)||typeof raw!=='string')return null;
  const prefix=app+'://auth/complete';
  if(raw.length>250||(!raw.startsWith(prefix+'#')&&!raw.startsWith(prefix+'?')))return null;
  const fields=new URLSearchParams(raw.slice(prefix.length+1));
  if([...fields.keys()].length!==2||fields.get('state')!==state)return null;
  const code=fields.get('code');
  return secretPattern.test(code||'')?code:null;
}

// The new handoff carries only a state identifier. The verifier and HttpOnly
// binding cookie stay in the initiating app; browser approval is mandatory.
export function callbackState(raw,app,state){
  if(!apps.has(app)||!statePattern.test(state)||typeof raw!=='string')return false;
  // Package-targeted Android intents deliver the same opaque state as a query.
  // Never accept a code, token, additional parameter or different app/host/path.
  const base=app+'://auth/complete';
  if(raw.length>160||(!raw.startsWith(base+'#')&&!raw.startsWith(base+'?')))return false;
  const fields=new URLSearchParams(raw.slice(base.length+1));
  return [...fields.keys()].length===1&&fields.get('state')===state;
}
export async function signIn({App,Browser,External,NativeAuth,request,send,provider,language,origin=defaultOrigin,signal,pollMs=10000,timeoutMs=590000,direct=false,nativeEnrollment=false}){
  const ro=language==='ro';
  const failed=ro?'Autentificarea nu s-a încheiat. Încearcă din nou.':'Sign-in did not finish. Please try again.';
  const handles=[];
  // Facebook's mobile Custom Tab can hand off to another Meta activity and
  // fail before the HTTPS callback. Use the same regular browser flow as Web.
  const nativeTab=direct&&NativeAuth&&await NativeAuth.available().then(r=>r?.supported===true).catch(()=>false);
  if(nativeEnrollment&&!nativeTab)throw Error(ro?'Actualizează sau activează Chrome pentru autentificare în aplicație. Poți folosi și parola.':'Enable or update Chrome for in-app sign-in, or use your password.');
  const external=!nativeTab&&provider==='facebook'&&!!External;
  let timer,wake,opened=false,completed=false;
  const notify=()=>{if(wake)wake()};
  const wait=ms=>new Promise(resolve=>{
    wake=()=>{clearTimeout(timer);wake=null;resolve()};
    timer=setTimeout(wake,ms);
  });
  const abort=()=>{notify();if(opened&&nativeTab&&NativeAuth.cancel)void NativeAuth.cancel().catch(()=>{});};
  signal?.addEventListener('abort',abort);
  try{
    if(signal?.aborted)return null;
    const {id}=await App.getInfo();
    if(signal?.aborted)return null;
    // send defaults to an empty JSON object; no email is required.
    const {state,verifier}=direct?await send('/mobile/begin-direct',{provider,app:id}):await send('/mobile/begin-provider');
    if(!statePattern.test(state||'')||!secretPattern.test(verifier||''))throw Error(failed);
    const url=browserUrl(provider,state,id,origin,direct,nativeTab,nativeEnrollment);
    let callbackSeen=false,returnCode=null,callbackFailed=false,alreadyReturned=false;
    const onReturn=raw=>{
      if(direct){
        const code=callbackCode(raw,id,state);
        if(code){returnCode=code;callbackFailed=false;callbackSeen=true;notify();return;}
        const base=id+'://auth/complete';
        if(typeof raw==='string'&&raw.length<160&&(raw.startsWith(base+'?')||raw.startsWith(base+'#'))){
          const fields=new URLSearchParams(raw.slice(base.length+1));
          if([...fields.keys()].length===2&&fields.get('state')===state){
            if(fields.get('done')==='1'){alreadyReturned=true;callbackSeen=true;notify();return;}
            if(fields.get('error')==='retry'&&!returnCode&&!alreadyReturned){callbackFailed=true;notify();return;}
          }
        }
      }
      if(callbackState(raw,id,state)){callbackSeen=true;notify();}
    };
    handles.push(await App.addListener('appUrlOpen',event=>onReturn(event.url)));
    // Lifecycle and browser dismissal are only hints, NOT authentication results.
    handles.push(await App.addListener('appStateChange',event=>{if(event.isActive)notify()}));
    if(!nativeTab&&!external)handles.push(await Browser.addListener('browserFinished',notify));
    if(signal?.aborted)return null;
    opened=true;
    const deadline=Date.now()+timeoutMs;
    if(nativeTab){
      // A supported Auth Tab returns its callback directly to this app.
      const result=await NativeAuth.open({url});
      if(signal?.aborted)return null;
      // Some browsers deliver the verified app URL through onNewIntent before
      // Android closes the tab with RESULT_CANCELED.
      if(result?.cancelled&&!returnCode&&!callbackFailed&&!alreadyReturned){
        // Activity result and the app intent may arrive in either order.
        await wait(350);
        if(!returnCode&&!callbackFailed&&!alreadyReturned)return null;
      }
      onReturn(result?.url);
      // An earlier duplicate callback may have reported retry before the
      // provider exchange completed. Only accept the original state-bound code.
      if(callbackFailed&&!returnCode&&!alreadyReturned){
        const grace=Math.min(deadline,Date.now()+2000);
        while(!signal?.aborted&&callbackFailed&&!returnCode&&!alreadyReturned&&Date.now()<grace)
          await wait(grace-Date.now());
      }
      if(!callbackSeen&&!callbackFailed&&!alreadyReturned)throw Error(failed);
    }else if(external){
      const launched=await External.openUrl({url});
      if(launched?.completed!==true)throw Error(ro?'Nu s-a putut deschide browserul pentru Facebook.':'Could not open the browser for Facebook sign-in.');
    }else await Browser.open({url});
    if(!returnCode&&!callbackFailed&&!alreadyReturned&&typeof App.getLaunchUrl==='function'){
      const launch=await App.getLaunchUrl().catch(()=>null);
      onReturn(launch?.url);
    }
    let lastAttempt=0,exchangeStarted=false;
    while(Date.now()<deadline&&!signal?.aborted){
      if(callbackFailed&&!returnCode&&!alreadyReturned)throw Error(failed);
      if(alreadyReturned&&!returnCode){
        // A replay completion is not an authorization code. Only an existing
        // locally authenticated session may be restored; never issue a session.
        const current=await request('/me').catch(()=>null);
        if(signal?.aborted)return null;
        if(!current?.user?.id||!current.csrf)throw Error(failed);
        completed=true;
        return current;
      }
      // A real callback can accelerate the next check, but noisy lifecycle events
      // cannot create a request storm. Keep the provider window open while pending.
      const delay=returnCode&&!exchangeStarted?0:callbackSeen?Math.max(0,1500-(Date.now()-lastAttempt)):Math.max(0,pollMs-(Date.now()-lastAttempt));
      if(delay>0){await wait(Math.min(delay,Math.max(0,deadline-Date.now())));continue;}
      callbackSeen=false;
      lastAttempt=Date.now();
      let result;
      try{
        if(direct&&returnCode){
          exchangeStarted=true;
          result=await send('/mobile/exchange-direct',{state,verifier,code:returnCode});
        }else if(direct){
          const status=await send('/mobile/direct-status',{state,verifier});
          if(signal?.aborted)return null;
          if(returnCode||callbackFailed||alreadyReturned)continue;
          if(!status?.enrollment)continue; // never redeem a linked identity by polling
          result=await send('/mobile/resume',{state,verifier});
        }else result=await send('/mobile/resume',{state,verifier});
      }
      catch(e){
        if(e.status&&e.status!==408&&e.status!==429&&e.status<500)throw e;
        continue;
      }
      if(signal?.aborted)return null;
      if(result?.pending)continue;
      if(nativeEnrollment&&returnCode&&['register','link'].includes(result?.enrollment)){
        completed=true;
        return {enrollment:result.enrollment};
      }
      if(!result?.user?.id||!result.csrf)throw Error(failed);
      // The one-time ticket was consumed; verify the new app cookie independently.
      let session;
      for(let attempt=0;attempt<3;attempt++){
        try{session=await request('/me');if(session?.user?.id===result.user.id&&session.csrf===result.csrf)break;}
        catch{}
        if(signal?.aborted)return null;
        if(attempt<2)await wait(1000);
      }
      if(!session?.user?.id||session.user.id!==result.user.id||!session.csrf||session.csrf!==result.csrf)throw Error(failed);
      if(signal?.aborted)return null;
      completed=true;
      return session;
    }
    if(signal?.aborted)return null;
    throw Error(ro?'Sesiunea de autentificare a expirat. Încearcă din nou.':'The sign-in session expired. Please try again.');
  }finally{
    clearTimeout(timer);
    signal?.removeEventListener('abort',abort);
    await Promise.allSettled(handles.map(h=>h.remove()));
    // Never close the authorization window on a mere app lifecycle transition.
    if(opened&&!nativeTab&&!external&&(completed||signal?.aborted))await Browser.close().catch(()=>{});
  }
}
