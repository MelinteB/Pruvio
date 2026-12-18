import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUrl,callbackCode,callbackState,signIn} from './sign-in.mjs';
const state='a'.repeat(64),code='c'.repeat(43),verifier='b'.repeat(43);
for(const id of ['io.pruvs.core','io.pruvs.core.qa']){
 const callback=id+'://auth/complete#state='+state;
 test(id+' uses only a fixed origin and a bound callback',()=>{
  for(const provider of ['google','linkedin','yahoo','facebook','tiktok','instagram','apple','telegram','browser']){
   const url=new URL(browserUrl(provider,state,id));
   assert.equal(url.origin,'https://pruvs-core-staging.onrender.com');
   assert.equal(url.searchParams.get('next'),'/mobile-return?state='+state+'&app='+id);
   assert.equal(url.href.includes(verifier),false);
  }
  assert.throws(()=>browserUrl('other',state,id));
  assert.equal(callbackState(callback,id,state),true);
  assert.equal(callbackCode(callback+'&code='+code,id,state),code);
  for(const invalid of [callback+'&state='+state,callback+'&code='+code,callback.replace('#','?')+'&extra=bad',callback.replace('auth/','auth.evil/'),callback.replace(state,'0'.repeat(64)),callback.replace(id,'another.app')])
   assert.equal(callbackState(invalid,id,state),false);
 });
 for(const mode of ['callback','manual','closed','invalid-session']){
  test(id+' provider selection without typed email: '+mode,async()=>{
   let listeners={},browserFinished,removed=0;
   const session={user:{id:10,email:'chosen@example.test'},csrf:'verified'};
   const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{listeners[type]=fn;return {remove(){removed++}}}};
   const Browser={addListener:async(type,fn)=>{browserFinished=fn;return {remove(){removed++}}},open:async()=>{
     if(mode==='manual'){listeners.appStateChange({isActive:false});listeners.appStateChange({isActive:true});}
     else if(mode==='closed')browserFinished();
     else listeners.appUrlOpen({url:callback});
   },close:async()=>{}};
   const send=async(path,payload)=>{
    if(path==='/mobile/begin-provider'){assert.equal(payload,undefined);return {state,verifier};}
    assert.equal(path,'/mobile/resume');assert.deepEqual(payload,{state,verifier});return session;
   };
   const auth=signIn({App,Browser,send,request:async()=>mode==='invalid-session'?null:session,provider:'google',language:'en'});
   if(mode==='invalid-session')await assert.rejects(auth,/did not finish/);else assert.deepEqual(await auth,session);
   assert.equal(removed,3);
  });
 }
}
test('production authorization stays on pruvs.io',()=>{
 const url=new URL(browserUrl('google',state,'io.pruvs.core.qa','https://pruvs.io'));
 assert.equal(url.origin,'https://pruvs.io');
 assert.throws(()=>browserUrl('google',state,'io.pruvs.core.qa','https://other.invalid'));
});

test('provider stays open through pending responses and repeated foreground events',async()=>{
 let listeners={},closed=0,polls=0;
 const session={user:{id:10,email:'chosen@example.test'},csrf:'verified'};
 const App={getInfo:async()=>({id:'io.pruvs.core.qa'}),addListener:async(type,fn)=>{listeners[type]=fn;return {remove(){}}}};
 const Browser={addListener:async(type,fn)=>{listeners[type]=fn;return {remove(){}}},open:async()=>{listeners.appStateChange({isActive:false});listeners.appStateChange({isActive:true});listeners.browserFinished();},close:async()=>{closed++}};
 const send=async(path)=>{if(path==='/mobile/begin-provider')return {state,verifier};assert.equal(closed,0);polls++;if(polls<5){listeners.appStateChange({isActive:true});return {pending:true};}return session;};
 assert.deepEqual(await signIn({App,Browser,send,request:async()=>session,provider:'yahoo',language:'en',pollMs:5,timeoutMs:1000}),session);
 assert.equal(polls,5);assert.equal(closed,1);
});
test('explicit cancellation stops pending flow without issuing a session',async()=>{
 const controller=new AbortController();let closed=0,polls=0;
 const App={getInfo:async()=>({id:'io.pruvs.core.qa'}),addListener:async()=>({remove(){}})};
 const Browser={addListener:async()=>({remove(){}}),open:async()=>{},close:async()=>{closed++}};
 const send=async(path)=>{if(path==='/mobile/begin-provider')return {state,verifier};polls++;controller.abort();return {pending:true};};
 assert.equal(await signIn({App,Browser,send,request:async()=>{throw Error('must not fetch session')},provider:'facebook',language:'en',signal:controller.signal,pollMs:5,timeoutMs:1000}),null);
 assert.equal(polls,1);assert.equal(closed,1);
});

test('Facebook uses normal browser, retains verified session and accepts package-targeted callback',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'};
 const handlers={};let opened=0,polled=0;
 const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{handlers[type]=fn;return {remove(){}}}};
 const Browser={open:async()=>{throw Error('must not use custom tab')},addListener:async()=>{throw Error('no custom tab listener')},close:async()=>{throw Error('must not close external browser')}};
 const External={openUrl:async({url})=>{opened++;const parsed=new URL(url);assert.equal(parsed.origin,'https://pruvs.io');assert.equal(parsed.pathname,'/api/v1/auth/social/facebook/start');handlers.appUrlOpen({url:id+'://auth/complete?state='+state});return {completed:true}}};
 const send=async(path,payload)=>{if(path==='/mobile/begin-provider')return {state,verifier};polled++;assert.deepEqual(payload,{state,verifier});return session};
 assert.deepEqual(await signIn({App,Browser,External,send,request:async()=>session,provider:'facebook',language:'en',origin:'https://pruvs.io',pollMs:5,timeoutMs:1000}),session);
 assert.equal(opened,1);assert.equal(polled,1);
 assert.equal(callbackState(id+'://auth/complete?state='+state,id,state),true);
 assert.equal(callbackState(id+'://auth/complete?state='+state+'&token=bad',id,state),false);
 assert.equal(callbackState(id+'://auth/complete?state='+state+'#other',id,state),false);
});
test('failed Facebook browser launch cannot produce a session',async()=>{
 const App={getInfo:async()=>({id:'io.pruvs.core.qa'}),addListener:async()=>({remove(){}})};
 const External={openUrl:async()=>({completed:false})};
 const send=async path=>{assert.equal(path,'/mobile/begin-provider');return {state,verifier}};
 await assert.rejects(signIn({App,Browser:{},External,send,request:async()=>{throw Error('must not request session')},provider:'facebook',language:'en'}),/Could not open/);
});

test('direct Google or Yahoo sign-in exchanges only an actual app callback code',async()=>{
 for(const provider of ['google','yahoo','facebook','tiktok','linkedin','telegram']){
  const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'};
  const handlers={};let polls=0,exchanges=0;
  const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{handlers[type]=fn;return {remove(){}}}};
  const Browser={addListener:async()=>({remove(){}}),open:async({url})=>{assert.equal(new URL(url).searchParams.get('mobile_direct'),'true');},close:async()=>{}};
  const send=async(path,payload)=>{
    if(path==='/mobile/begin-direct'){assert.deepEqual(payload,{provider,app:id});return {state,verifier};}
    if(path==='/mobile/direct-status'){polls++;if(polls===2)handlers.appUrlOpen({url:id+'://auth/complete?state='+state+'&code='+code});return {pending:true,return_ready:true};}
    assert.equal(path,'/mobile/exchange-direct');assert.deepEqual(payload,{state,verifier,code});exchanges++;return session;
  };
  assert.deepEqual(await signIn({App,Browser,send,request:async()=>session,provider,language:'en',direct:true,pollMs:5,timeoutMs:5000}),session);
  assert.equal(polls,2);assert.equal(exchanges,1);
 }
});
test('direct mode does not offer browser passkeys or accept forged callbacks',()=>{
 assert.throws(()=>browserUrl('browser',state,'io.pruvs.core.qa','https://pruvs.io',true));
 assert.equal(callbackCode('io.pruvs.core.qa://auth/complete?state='+state+'&code='+code,'io.pruvs.core.qa',state),code);
 assert.equal(callbackCode('io.pruvs.core.qa://auth/complete?state='+state+'&code='+code+'&extra=bad','io.pruvs.core.qa',state),null);
});

test('native authentication tab delivers callback directly without a browser handoff',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'};
 const App={getInfo:async()=>({id}),addListener:async()=>({remove(){}})};
 const Browser={open:async()=>{throw Error('must not use legacy browser')},addListener:async()=>{throw Error('must not add legacy listener')}};
 const NativeAuth={available:async()=>({supported:true}),open:async({url})=>{
   assert.equal(new URL(url).searchParams.get('mobile_direct'),'true');
   assert.equal(new URL(url).searchParams.get('mobile_auth_tab'),'true');
   return {url:id+'://auth/complete?state='+state+'&code='+code};
 }};
 const send=async(path,payload)=>{
   if(path==='/mobile/begin-direct')return {state,verifier};
   assert.equal(path,'/mobile/exchange-direct');assert.deepEqual(payload,{state,verifier,code});return session;
 };
 assert.deepEqual(await signIn({App,Browser,NativeAuth,send,request:async()=>session,provider:'google',language:'en',direct:true}),session);
 NativeAuth.open=async()=>({cancelled:true});
 assert.equal(await signIn({App,Browser,NativeAuth,send,request:async()=>{throw Error('cancelled')},provider:'google',language:'en',direct:true}),null);
 NativeAuth.open=async()=>({url:'https://pruvs.io/login'});
 await assert.rejects(signIn({App,Browser,NativeAuth,send,request:async()=>{throw Error('invalid')},provider:'google',language:'en',direct:true}),/did not finish/);
});

test('Android verifies the matching app intent even when the Auth Tab reports dismissal',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'};
 const handlers={};
 const App={getInfo:async()=>({id}),addListener:async(k,f)=>{handlers[k]=f;return {remove(){delete handlers[k]}}}};
 const NativeAuth={available:async()=>({supported:true}),open:async()=>{
   handlers.appUrlOpen({url:id+'://auth/complete?state='+state+'&code='+code});
   return {cancelled:true};
 }};
 const send=async(path,data)=>{
   if(path==='/mobile/begin-direct')return {state,verifier};
   assert.equal(path,'/mobile/exchange-direct');
   assert.deepEqual(data,{state,verifier,code});
   return session;
 };
 assert.equal(await signIn({App,NativeAuth,send,request:async()=>session,provider:'google',direct:true}),session);
 assert.deepEqual(handlers,{});
});

test('cancellation during direct status cannot resume enrollment',async()=>{
 const id='io.pruvs.core.qa',controller=new AbortController();
 const App={getInfo:async()=>({id}),addListener:async()=>({remove(){}})};
 const Browser={open:async()=>{},close:async()=>{},addListener:App.addListener};
 const send=async path=>{
   if(path==='/mobile/begin-direct')return {state,verifier};
   assert.equal(path,'/mobile/direct-status');
   controller.abort();
   return {enrollment:true};
 };
 assert.equal(await signIn({App,Browser,send,signal:controller.signal,provider:'google',direct:true}),null);
});

test('duplicate completed callback closes the tab without minting another session',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'};
 const App={getInfo:async()=>({id}),addListener:async()=>({remove(){}})};
 const NativeAuth={available:async()=>({supported:true}),open:async()=>({url:id+'://auth/complete?state='+state+'&done=1'})};
 const send=async path=>{assert.equal(path,'/mobile/begin-direct');return {state,verifier}};
 assert.deepEqual(await signIn({App,NativeAuth,send,request:async()=>session,provider:'google',direct:true}),session);
 await assert.rejects(signIn({App,NativeAuth,send,request:async()=>null,provider:'google',direct:true}),/did not finish/);
});
test('successful callback is not overwritten by duplicate retry status',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'},handlers={};
 const App={getInfo:async()=>({id}),addListener:async(k,f)=>{handlers[k]=f;return {remove(){}}}};
 const NativeAuth={available:async()=>({supported:true}),open:async()=>{
   handlers.appUrlOpen({url:id+'://auth/complete?state='+state+'&code='+code});
   return {url:id+'://auth/complete?state='+state+'&error=retry'};
 }};
 const send=async(path,payload)=>{if(path==='/mobile/begin-direct')return {state,verifier};assert.equal(path,'/mobile/exchange-direct');assert.equal(payload.code,code);return session};
 assert.deepEqual(await signIn({App,NativeAuth,send,request:async()=>session,provider:'google',direct:true}),session);
});

test('native onboarding returns only a local action without creating a session',async()=>{
 const id='io.pruvs.core.qa';
 const App={getInfo:async()=>({id}),addListener:async()=>({remove(){}})};
 const NativeAuth={available:async()=>({supported:true}),open:async({url})=>{
   const query=new URL(url).searchParams;
   assert.equal(query.get('native_enrollment'),'true');
   assert.equal(query.get('mobile_auth_tab'),'true');
   return {url:id+'://auth/complete#state='+state+'&code='+code};
 }};
 for(const enrollment of ['link','register']){
   const send=async(path,payload)=>{
     if(path==='/mobile/begin-direct')return {state,verifier};
     assert.equal(path,'/mobile/exchange-direct');
     assert.deepEqual(payload,{state,verifier,code});
     return {enrollment};
   };
   assert.deepEqual(await signIn({App,NativeAuth,send,request:assert.fail,provider:'google',direct:true,nativeEnrollment:true}),{enrollment});
 }
});
test('unsupported browser cannot silently open the web app',async()=>{
 await assert.rejects(signIn({NativeAuth:{available:async()=>({supported:false})},Browser:{open:assert.fail},send:assert.fail,provider:'google',direct:true,nativeEnrollment:true}),/Chrome/);
});

test('LinkedIn late verified result wins over an early duplicate retry',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:5},csrf:'verified'},handlers={};
 const App={getInfo:async()=>({id}),addListener:async(k,f)=>{handlers[k]=f;return {remove(){delete handlers[k]}}}};
 const NativeAuth={available:async()=>({supported:true}),open:async()=>{
   setTimeout(()=>handlers.appUrlOpen({url:id+'://auth/complete#state='+state+'&code='+code}),25);
   return {url:id+'://auth/complete#state='+state+'&error=retry'};
 }};
 let writes=0;
 const send=async(path,payload)=>{
   if(path==='/mobile/begin-direct')return {state,verifier};
   assert.equal(path,'/mobile/exchange-direct');
   assert.deepEqual(payload,{state,verifier,code});
   writes++;
   return session;
 };
 assert.equal(await signIn({App,NativeAuth,send,request:async()=>session,provider:'linkedin',direct:true,nativeEnrollment:true}),session);
 assert.equal(writes,1);
 assert.deepEqual(handlers,{});
});
