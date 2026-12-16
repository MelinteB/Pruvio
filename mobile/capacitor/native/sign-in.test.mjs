import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUrl,callbackCode,signIn} from './sign-in.mjs';
const state='a'.repeat(64),code='c'.repeat(43),verifier='b'.repeat(43);
for(const id of ['io.pruvs.core','io.pruvs.core.qa']){
  const callback=id+'://auth/complete#state='+state+'&code='+code;
  test(id+' uses only a fixed origin and a bound callback',()=>{
    for(const provider of ['google','linkedin','yahoo','facebook','tiktok','instagram','browser']){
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
      const session={user:{id:10},csrf:'verified'};
      const App={getInfo:async()=>({id}),addListener:async(type,fn)=>{handler=fn;return {remove(){removed++}}}};
      const Browser={addListener:async()=>({remove(){removed++}}),open:async()=>{handler({url:callback})},close:async()=>{}};
      const send=async(path,payload)=>{
        if(path==='/mobile/begin')return {state,verifier};
        assert.equal(path,'/mobile/exchange');assert.deepEqual(payload,{state,verifier,code});return session;
      };
      const auth=signIn({App,Browser,send,request:async()=>valid?session:null,provider:'google',language:'en'});
      if(valid)assert.deepEqual(await auth,session);else await assert.rejects(auth,/did not finish/);
      assert.equal(removed,2);
    });
  }
}
