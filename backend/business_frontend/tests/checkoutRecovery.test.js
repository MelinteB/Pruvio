import test from 'node:test';
import assert from 'node:assert/strict';
import {readPendingCheckout,savePendingCheckout,clearPendingCheckout} from '../src/checkoutRecovery.js';
const account={merchant_id:'00000000-0000-4000-8000-000000000001',staff_id:'00000000-0000-4000-8000-000000000002'};
const rewardId='00000000-0000-4000-8000-000000000003';
test('persists only opaque id, isolates staff and prevents replacement',()=>{
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
 assert.equal(savePendingCheckout(account,{rewardId,code:'secret',sale_reference:'private'},storage),true);
 assert.deepEqual(readPendingCheckout(account,storage),{rewardId});
 assert.equal([...map.values()][0],JSON.stringify({rewardId}));
 assert.equal(readPendingCheckout({...account,staff_id:rewardId},storage),null);
 assert.equal(savePendingCheckout(account,{rewardId:account.staff_id},storage),false);
 clearPendingCheckout(account,storage,account.staff_id);
 assert.deepEqual(readPendingCheckout(account,storage),{rewardId});
 clearPendingCheckout(account,storage,rewardId);
 assert.equal(readPendingCheckout(account,storage),null);
});
test('fails closed if storage is denied',()=>{
 const storage={getItem(){throw Error('denied')},setItem(){throw Error('denied')}};
 assert.equal(savePendingCheckout(account,{rewardId},storage),false);
});
