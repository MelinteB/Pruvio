import test from 'node:test';
import assert from 'node:assert/strict';
import {enrollDevice,disableDevice,remember,deviceFor,loginDevice} from './device-login.mjs';
function fixture(){
 const m=new Map();
 globalThis.localStorage={getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)};
 const session={user:{id:3},csrf:'new session'};
 const plugin={authenticate:async({action,device,nonce})=>{
   assert.match(device,/^[a-f0-9]{64}$/);assert.equal(nonce,action==='login'?'second':'first');
   return {signature:'proof',public_key:'public'};
 },forget:async()=>{}};
 const send=async(path,body)=>{
  assert.match(body.device,/^[a-f0-9]{64}$/);
  if(path.endsWith('/setup'))return {nonce:'first'};
  if(path.endsWith('/challenge'))return {nonce:'second'};
  if(path.endsWith('/disable'))return {enabled:false};
  assert.equal(body.signature,'proof');
  if(path.endsWith('/enroll'))return {enabled:true};
  assert.equal(path,'/mobile/biometric/login');
  return session;
 };
 return {plugin,send,session};
}
test('device survives clearing the logged-in session and can be disabled',async()=>{
 const {plugin,send,session}=fixture();
 await enrollDevice(3,plugin,send);
 assert.ok(deviceFor());
 assert.equal(await loginDevice(plugin,send,async()=>session),session);
 await disableDevice(3,plugin,send);
 assert.equal(deviceFor(),null);
});
test('other accounts never receive the fingerprint shortcut',async()=>{
 const {plugin,send}=fixture(); await enrollDevice(3,plugin,send);remember(8);
 assert.equal(deviceFor(),null);
 await assert.rejects(loginDevice(plugin,send,assert.fail));
});
test('cancelled enrollment saves nothing and cancelled login preserves the key',async()=>{
 const {plugin,send}=fixture();
 const cancel={...plugin,authenticate:async()=>{throw Error('cancelled')}};
 await assert.rejects(enrollDevice(3,cancel,send));assert.equal(deviceFor(),null);
 await enrollDevice(3,plugin,send);
 await assert.rejects(loginDevice(cancel,send,assert.fail));assert.ok(deviceFor());
 await assert.rejects(loginDevice(plugin,send,async()=>({user:{id:9},csrf:'new session'})));
 await assert.rejects(loginDevice(plugin,async()=>{throw {status:401}},assert.fail));
 assert.equal(deviceFor(),null);
});
