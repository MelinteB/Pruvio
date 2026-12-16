// Keep only the opaque reward ID, never voucher codes, fiscal references or amounts.
const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
function key(account){
 if(!uuid.test(account?.merchant_id||'')||!uuid.test(account?.staff_id||''))return null;
 return 'pruvs-checkout-recovery-v1:'+account.merchant_id+':'+account.staff_id;
}
export function readPendingCheckout(account,storage){
 try{const k=key(account);if(!k)return null;const item=JSON.parse((storage??globalThis.localStorage).getItem(k)||'null');return uuid.test(item?.rewardId||'')?{rewardId:item.rewardId}:null}catch{return null}
}
export function savePendingCheckout(account,attempt,storage){
 try{const k=key(account);if(!k||!uuid.test(attempt?.rewardId||''))return false;
 const s=storage??globalThis.localStorage,existing=readPendingCheckout(account,s);
 if(existing&&existing.rewardId!==attempt.rewardId)return false;
 s.setItem(k,JSON.stringify({rewardId:attempt.rewardId}));
 return readPendingCheckout(account,s)?.rewardId===attempt.rewardId;
 }catch{return false}
}
export function clearPendingCheckout(account,storage,expectedRewardId){
 try{const k=key(account),s=storage??globalThis.localStorage;if(k&&(!expectedRewardId||readPendingCheckout(account,s)?.rewardId===expectedRewardId))s.removeItem(k)}catch{}
}
