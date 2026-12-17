// Notification payloads may only resolve authenticated internal event routes.
export function notificationRoute(raw){
 if(typeof raw!=='string')return null;
 return /^\/notifications\/open\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(raw)||/^\/notifications#confirm=[A-Za-z0-9_-]{43}$/.test(raw)?raw:null;
}
export function localId(id){
 let hash=0;for(const c of String(id))hash=(Math.imul(hash,31)+c.charCodeAt(0))|0;
 return (hash&0x7fffffff)||1;
}

// A cold-start notification waits for the registered account to be restored.
// A different account must never inherit a pending notification.
export function notificationTap(raw,record){
 const target=notificationRoute(raw);
 return target&&record?.userId!=null?{target,userId:record.userId}:null;
}
export function resolveNotificationTap(pending,userId){
 if(!pending)return {pending:null,target:null};
 if(userId==null)return {pending,target:null};
 return {pending:null,target:pending.userId===userId?notificationRoute(pending.target):null};
}
