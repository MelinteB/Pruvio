import test from 'node:test';
import assert from 'node:assert/strict';
import {notificationRoute,localId,notificationTap,resolveNotificationTap} from './notification-route.mjs';
test('only authenticated notification routes can be opened',()=>{
 const path='/notifications/open/12345678-1234-1234-1234-123456789abc';
 assert.equal(notificationRoute(path),path);
 assert.equal(notificationRoute('/notifications#confirm='+'a'.repeat(43)),'/notifications#confirm='+'a'.repeat(43));
 for(const invalid of ['https://pruvs.io'+path,'//evil.test',path+'?next=evil','/account','/notifications#confirm=bad'])assert.equal(notificationRoute(invalid),null);
 assert.equal(localId(path),localId(path));assert.ok(localId(path)>0);
});

test('native notification opens inside the restored account only',()=>{
 const target='/notifications/open/12345678-1234-1234-1234-123456789abc';
 const tap=notificationTap(target,{userId:7});
 assert.deepEqual(resolveNotificationTap(tap,null),{pending:tap,target:null});
 assert.deepEqual(resolveNotificationTap(tap,7),{pending:null,target});
 assert.deepEqual(resolveNotificationTap(tap,8),{pending:null,target:null});
 assert.equal(notificationTap('https://pruvs.io'+target,{userId:7}),null);
 assert.equal(notificationTap(target,null),null);
 assert.equal(resolveNotificationTap(notificationTap('/notifications#confirm='+'a'.repeat(43),{userId:7}),7).target,'/notifications#confirm='+'a'.repeat(43));
});
