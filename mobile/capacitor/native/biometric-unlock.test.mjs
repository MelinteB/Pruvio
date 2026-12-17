import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyBiometric} from './biometric-unlock.mjs';
function options(overrides={}){return {native:true,userId:7,strength:1,reason:'Unlock Pruvs',biometric:{checkBiometry:async()=>({strongBiometryIsAvailable:true}),authenticate:async opts=>assert.equal(opts.allowDeviceCredential,false)},request:async()=>({user:{id:7}}),...overrides}}
test('valid session unlocks with strong biometric',async()=>assert.equal(await verifyBiometric(options()),true));
test('web cannot unlock',async()=>assert.rejects(verifyBiometric(options({native:false}))));
test('expired or changed session stays locked',async()=>{for(const response of [null,{user:{id:8}}])await assert.rejects(verifyBiometric(options({request:async()=>response})));});
test('unavailable biometric or cancellation stays locked',async()=>{await assert.rejects(verifyBiometric(options({biometric:{checkBiometry:async()=>({strongBiometryIsAvailable:false}),authenticate:async()=>assert.fail()}})));await assert.rejects(verifyBiometric(options({biometric:{checkBiometry:async()=>({strongBiometryIsAvailable:true}),authenticate:async()=>{throw Error('cancelled')}}})));});
