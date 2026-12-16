import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUrl,callbackCode,callbackState,signIn} from './sign-in.mjs';
const state='a'.repeat(64),code='c'.repeat(43),verifier='b'.repeat(43);
for(const id of ['io.pruvs.core','io.pruvs.core.qa']){
 const callback=id+'://auth/complete#state='+state;
 test(id+' uses only a fixed origin and a bound callback',()=>{
  for(const provider of ['google','linkedin','yahoo','facebook','tiktok','instagram','apple','browser']){
   const url=new URL(browserUrl(provider,state,id));
   assert.equal(url.origin,'https://pruvs-core-staging.onrender.com');
   assert.equal(url.searchParams.get('next'),'/mobile-return?state='+state+'&app='+id);
   assert.equal(url.href.includes(verifier),false);
  }
  assert.throws(()=>browserUrl('other',state,id));
  assert.equal(callbackState(callback,id,state),true);
  assert.equal(callbackCode(callback+'&code='+code,id,state),code);
  for(const invalid of [callback+'&state='+state,callback+'&code='+code,callback.replace('#','?'),callback.replace('auth/','auth.evil/'),callback.replace(state,'0'.repeat(64)),callback.replace(id,'another.app')])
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
