import test from 'node:test';
import assert from 'node:assert/strict';
import {notificationRoute,localId} from './notification-route.mjs';
test('only authenticated notification routes can be opened',()=>{
 const path='/notifications/open/12345678-1234-1234-1234-123456789abc';
 assert.equal(notificationRoute(path),path);
 assert.equal(notificationRoute('/notifications#confirm='+'a'.repeat(43)),'/notifications#confirm='+'a'.repeat(43));
 for(const invalid of ['https://pruvs.io'+path,'//evil.test',path+'?next=evil','/account','/notifications#confirm=bad'])assert.equal(notificationRoute(invalid),null);
 assert.equal(localId(path),localId(path));assert.ok(localId(path)>0);
});
