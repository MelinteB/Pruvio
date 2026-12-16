import test from 'node:test';
import assert from 'node:assert/strict';
import {onboardingState} from '../src/merchantOnboarding.js';
test('empty setup cannot skip steps',()=>{assert.deepEqual(onboardingState().steps.map(s=>s.enabled),[true,false,false,false])});
test('existing resources remain scoped to selected location',()=>{
 const stores=[{id:'a',active:true},{id:'b',active:true},{id:'c',active:false}];
 const programs=[{id:'p1',store_id:'a',status:'published'},{id:'p2',store_id:'b',status:'draft'}];
 const promotions=[{id:'c1',program_id:'p1',status:'published',is_live:true,expires_at:'2030-01-01'}];
 const inputs={stores,programs,promotions,now:Date.parse('2026-12-16')};
 assert.equal(onboardingState({...inputs,selectedLocation:'a'}).steps.every(s=>s.done),true);
 const b=onboardingState({...inputs,selectedLocation:'b'});
 assert.equal(b.program.id,'p2');assert.equal(b.campaign,null);
 assert.deepEqual(b.steps.map(s=>s.done),[true,false,false,false]);
});
test('paused and expired campaigns never complete publish',()=>{
 const stores=[{id:'a',active:true}];const programs=[{id:'p',store_id:'a',status:'published'}];
 for(const c of [{status:'paused',is_live:true},{status:'published',is_live:true,expires_at:'2020-01-01'}]){
  const state=onboardingState({stores,programs,promotions:[{...c,program_id:'p'}]});
  assert.equal(state.steps[2].done,true);assert.equal(state.steps[3].done,false);
 }
});

test('explicit program choice cannot select a different location',()=>{
 const stores=[{id:'a',active:true},{id:'b',active:true}];
 const programs=[{id:'p1',store_id:'a',status:'published'},{id:'p2',store_id:'a',status:'draft'},{id:'p3',store_id:'b',status:'published'}];
 assert.equal(onboardingState({stores,programs,selectedLocation:'a',selectedProgram:'p2'}).program.id,'p2');
 assert.equal(onboardingState({stores,programs,selectedLocation:'a',selectedProgram:'p3'}).program.id,'p1');
});
