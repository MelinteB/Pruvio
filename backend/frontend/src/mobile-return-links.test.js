import {describe,it,expect} from 'vitest';
import {appReturnLinks} from './mobile-return-links';
const state='a'.repeat(64);
describe('secure app return',()=>{
 it('targets the exact installed Android package without credentials',()=>{
  for(const id of ['io.pruvs.core','io.pruvs.core.qa']){
   const {automatic,manual}=appReturnLinks(id,state,true);
   expect(automatic).toBe(id+'://auth/complete#state='+state);
   expect(manual).toBe('intent://auth/complete?state='+state+'#Intent;scheme='+id+';package='+id+';end');
  }
 });
 it('keeps the custom scheme on iOS',()=>{const r=appReturnLinks('io.pruvs.core',state,false);expect(r.manual).toBe(r.automatic)});
 it('rejects unknown packages and malformed state',()=>{
  expect(()=>appReturnLinks('evil.app',state,true)).toThrow();
  expect(()=>appReturnLinks('io.pruvs.core.qa',state+';package=evil.app',true)).toThrow();
 });
});
