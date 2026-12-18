import test from 'node:test';
import assert from 'node:assert/strict';
import {makeLocation} from './foreground-location.mjs';
test('requests foreground approximate location only after user invokes lookup',async()=>{
 let asked=0,read=0;
 const plugin={checkPermissions:async()=>({location:'prompt',coarseLocation:'prompt'}),requestPermissions:async opts=>{asked++;assert.deepEqual(opts.permissions,['coarseLocation']);return {coarseLocation:'granted'}},getCurrentPosition:async opts=>{read++;assert.equal(opts.enableHighAccuracy,false);return {coords:{latitude:44,longitude:26}}}};
 const geo=makeLocation(plugin);assert.equal(asked,0);
 const result=await new Promise((ok,no)=>geo.getCurrentPosition(ok,no,{enableHighAccuracy:true}));
 assert.equal(result.coords.latitude,44);assert.equal(asked,1);assert.equal(read,1);
});
test('permission denial falls back without reading location',async()=>{
 let read=0;const plugin={checkPermissions:async()=>({location:'denied'}),requestPermissions:async()=>({location:'denied'}),getCurrentPosition:async()=>{read++}};
 await assert.rejects(new Promise((ok,no)=>makeLocation(plugin).getCurrentPosition(ok,no)),/permission/);
 assert.equal(read,0);
});
test('receipt lookup requests precise foreground location and leaves discovery unchanged',async()=>{
 const geo=makeLocation({checkPermissions:async()=>({coarseLocation:'granted'}),
 requestPermissions:async opts=>{assert.deepEqual(opts.permissions,['location']);return {location:'granted'}},
 getCurrentPosition:async opts=>{assert.equal(opts.enableHighAccuracy,true);return {coords:{latitude:44,longitude:26}}}},true);
 await new Promise((ok,no)=>geo.getCurrentPosition(ok,no));
});
