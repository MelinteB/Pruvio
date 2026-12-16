import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUrl,callbackCode,signIn} from './sign-in.mjs';
const state='a'.repeat(64),code='c'.repeat(43),verifier='b'.repeat(43);
for(const id of ['io.pruvs.core','io.pruvs.core.qa']){
  const callback=id+'://auth/complete#state='+state+'&code='+code;
  test(id+' uses only a fixed origin and a bound callback',()=>{
    for(const provider of ['google','linkedin','yahoo','facebook','tiktok','instagram','apple','browser']){
      const url=new URL(browserUrl(provider,state,id));
      assert.equal(url.origin,'https://pruvs-core-staging.onrender.com');
      assert.equal(url.searchParams.get('next'),'/mobile-return?state='+state+'&app='+id);
      assert.equal(url.href.includes(verifier),false);
    }
    assert.throws(()=>browserUrl('other',state,id));
    assert.equal(callbackCode(callback,id,state),code);
    for(const invalid of [callback+'&code='+code,callback.replace('#','?'),callback.replace('auth/','auth.evil/'),callback.replace(state,'0'.repeat(64)),callback.replace(code,'x'),callback.replace(id,'another.app')]){
      assert.equal(callbackCode(invalid,id,state),null);
    }
  });
  for(const valid of [true,false]){
    test(id+' checks persistent authentication '+valid,async()=>{
      let handler,removed=0;
      const session={user:{id:10,email:'chosen@example.test'},csrf:'verified'};
      const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{handler=fn;return {remove(){removed++}}}};
      const Browser={addListener:async()=>({remove(){removed++}}),open:async()=>{handler({url:callback})},close:async()=>{}};
      const send=async(path,payload)=>{
        if(path==='/mobile/begin-verified'){assert.deepEqual(payload,{email:'chosen@example.test'});return {state,verifier};}
        assert.equal(path,'/mobile/exchange');assert.deepEqual(payload,{state,verifier,code});return session;
      };
      const auth=signIn({App,Browser,send,request:async()=>valid?session:null,provider:'google',language:'en',expectedEmail:' Chosen@example.test '});
      if(valid)assert.deepEqual(await auth,session);else await assert.rejects(auth,/did not finish/);
      assert.equal(removed,2);
    });
  }
}

test('wrong account is rejected and unexpected app session revoked',async()=>{
 const id='io.pruvs.core.qa',session={user:{id:99,email:'other@example.test'},csrf:'verified'};
 let handler,revoked=false;
 const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{handler=fn;return {remove(){}}}};
 const Browser={addListener:async()=>({remove(){}}),open:async()=>handler({url:id+'://auth/complete#state='+state+'&code='+code}),close:async()=>{}};
 await assert.rejects(signIn({App,Browser,send:async path=>path==='/mobile/begin-verified'?{state,verifier}:session,request:async(path,options)=>{if(path==='/auth/logout'){revoked=true;assert.equal(options.headers['X-CSRF-Token'],'verified');return null;}return session;},provider:'google',language:'en',expectedEmail:'chosen@example.test'}),/did not finish/);
 assert.equal(revoked,true);
});

test('production authorization stays on pruvs.io',()=>{
 const url=new URL(browserUrl('google',state,'io.pruvs.core.qa','https://pruvs.io'));
 assert.equal(url.origin,'https://pruvs.io');
 assert.throws(()=>browserUrl('google',state,'io.pruvs.core.qa','https://other.invalid'));
});
