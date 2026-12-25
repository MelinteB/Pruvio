// Browser-local receipt originals for Free; paid accounts also get an offline copy.
// Each record is scoped to the signed-in user and case. No localStorage/base64 files.
const DB='pruvs-receipt-originals-v1';
const STORE='files';
function open(){
  return new Promise((resolve,reject)=>{
    if(!globalThis.indexedDB){reject(new Error('Offline file storage is unavailable in this browser.'));return;}
    const req=indexedDB.open(DB,1);
    req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains(STORE))req.result.createObjectStore(STORE)};
    req.onsuccess=()=>resolve(req.result);
    req.onerror=()=>reject(req.error||new Error('Could not access device storage.'));
  });
}
async function transaction(mode,operation){
  const db=await open();
  return new Promise((resolve,reject)=>{
    let result;
    const tx=db.transaction(STORE,mode);
    let req;
    try{req=operation(tx.objectStore(STORE))}catch(e){db.close();reject(e);return}
    req.onsuccess=()=>{result=req.result};
    tx.oncomplete=()=>{db.close();resolve(result)};
    tx.onerror=()=>{db.close();reject(tx.error||new Error('Device storage failed.'))};
    tx.onabort=()=>{db.close();reject(tx.error||new Error('Device storage was cancelled.'))};
  });
}
// Case zero is the temporary storage check before processing a free scan.
export function receiptKey(uid,caseId){
 const valid=v=>(typeof v==='number'||typeof v==='string')&&/^\d+$/.test(String(v))&&Number.isSafeInteger(Number(v));
 if(!valid(uid)||Number(uid)<1||!valid(caseId))throw new Error('Invalid receipt storage identity.');
 return String(Number(uid))+':'+Number(caseId);
}
export function saveLocalReceipt(uid,caseId,file,position=null){return transaction('readwrite',store=>store.put({
  position,filename:file.name,type:file.type,blob:file,savedAt:Date.now()
},receiptKey(uid,caseId)))}
export function getLocalReceipt(uid,caseId){return transaction('readonly',store=>store.get(receiptKey(uid,caseId)))}
export function deleteLocalReceipt(uid,caseId){return transaction('readwrite',store=>store.delete(receiptKey(uid,caseId)))}
export async function downloadLocalReceipt(uid,caseId){
  const entry=await getLocalReceipt(uid,caseId);
  if(!entry)throw new Error('This receipt was stored on another device, or your browser storage has been cleared.');
  const url=URL.createObjectURL(entry.blob);
  const a=document.createElement('a');a.href=url;a.download=entry.filename||'receipt';document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
