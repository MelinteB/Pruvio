import test from 'node:test';
import assert from 'node:assert/strict';
import {saveAdminSession,restoreAdminSession,saveBusinessSession,restoreBusinessSession} from '../src/authSession.js';
test('merchant and administrator sessions do not overwrite each other',()=>{
 const values=new Map();
 const storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};
 saveBusinessSession('merchant-token',storage);saveAdminSession('admin-token',storage);
 assert.equal(restoreBusinessSession(storage),'merchant-token');
 assert.equal(restoreAdminSession(storage),'admin-token');
 saveAdminSession('',storage);
 assert.equal(restoreBusinessSession(storage),'merchant-token');
 assert.equal(restoreAdminSession(storage),'');
});
