import test from 'node:test';
import assert from 'node:assert/strict';
import {routeLink} from './mobile-navigation.mjs';
for(const scheme of ['https:','capacitor:']){
 const location=new URL(scheme+'//pruvs-core-staging.onrender.com/');
 test(scheme+' local route and cross-environment isolation',()=>{
  assert.deepEqual(routeLink('https://pruvs-core-staging.onrender.com/bill/demo?view=people',location),{path:'/bill/demo?view=people'});
  assert.deepEqual(routeLink('/rewards?tab=wallet',location),{path:'/rewards?tab=wallet'});
  assert.deepEqual(routeLink('https://pruvs.io/bill/demo',location),{blocked:true});
  assert.equal(routeLink('https://pruvs-core-staging.onrender.com/api/v1/auth/social/google/start',location),null);
  assert.equal(routeLink('https://pruvs-core-staging.onrender.com.evil.test/bill/demo',location),null);
  assert.equal(routeLink('https://evil.test/rewards',location),null);
 });
}
