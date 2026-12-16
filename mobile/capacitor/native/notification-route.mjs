// Notification payloads may only resolve authenticated internal event routes.
export function notificationRoute(raw){
 if(typeof raw!=='string')return null;
 return /^\/notifications\/open\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(raw)||/^\/notifications#confirm=[A-Za-z0-9_-]{43}$/.test(raw)?raw:null;
}
export function localId(id){
 let hash=0;for(const c of String(id))hash=(Math.imul(hash,31)+c.charCodeAt(0))|0;
 return (hash&0x7fffffff)||1;
}
