import {it,expect,vi,beforeEach,afterEach} from 'vitest';
import {request,uploadFile,setIdentity,getLastFailureRequestId} from './api';
import {receiptKey} from './localReceipts';

const alice={user:{id:5},csrf:'one'};
const bob={user:{id:7},csrf:'two'};
const deferred=()=>{let finish;const promise=new Promise(resolve=>{finish=resolve});return {promise,finish}};
const success=data=>({status:200,ok:true,json:async()=>data});
beforeEach(()=>{setIdentity(alice)});
afterEach(()=>{setIdentity(null);vi.unstubAllGlobals()});

it('ignores a previous account even if it signs back in while parsing history',async()=>{
 const body=deferred();
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue({status:200,ok:true,json:()=>body.promise}));
 const pending=request('/history');
 await Promise.resolve();
 setIdentity(null);setIdentity(alice);
 body.finish({private:'old'});
 await expect(pending).rejects.toMatchObject({code:'session_changed'});
});
it('keeps new requests separate when the old history finishes late',async()=>{
 const a=deferred(),b=deferred();
 const fetch=vi.fn().mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise);
 vi.stubGlobal('fetch',fetch);
 const previous=request('/history');
 setIdentity(bob);
 const next=request('/history');
 a.finish(success('alice'));
 await expect(previous).rejects.toMatchObject({name:'AbortError'});
 expect(request('/history')).toBe(next);
 b.finish(success('bob'));
 expect(await next).toBe('bob');
 expect(fetch).toHaveBeenCalledTimes(2);
});
it('permits a normal refresh and the public startup configuration',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(success(1)));
 const read=request('/history');
 setIdentity({...alice});
 expect(await read).toBe(1);
 const config=request('/config');
 setIdentity(bob);
 expect(await config).toBe(1);
});
it('clears failure identifiers on account change and ignores late errors',async()=>{
 const failure={status:400,ok:false,json:async()=>({detail:'test'}),headers:{get:()=> 'request-one'}};
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(failure));
 await expect(request('/history')).rejects.toMatchObject({status:400});
 expect(getLastFailureRequestId()).toBe('request-one');
 const pending=request('/inbox');
 setIdentity(bob);
 await expect(pending).rejects.toMatchObject({code:'session_changed'});
 expect(getLastFailureRequestId()).toBe('');
});
it('stops uploads before sending if the selected account changed',async()=>{
 const start=vi.fn();
 vi.stubGlobal('XMLHttpRequest',start);
 await expect(uploadFile(new File(['x'],'a.jpg'),vi.fn(),undefined,{ownerId:7})).rejects.toMatchObject({code:'session_changed'});
 expect(start).not.toHaveBeenCalled();
});
it('ignores a scan result after sign out',async()=>{
 let xhr;
 vi.stubGlobal('XMLHttpRequest',class {
  upload={};open(){}setRequestHeader(){}send(){xhr=this}
 });
 const pending=uploadFile(new File(['x'],'a.jpg'),vi.fn(),undefined,{ownerId:5});
 setIdentity(null);
 xhr.status=200;xhr.responseText='{"case_id":19}';xhr.onload();
 await expect(pending).rejects.toMatchObject({code:'session_changed'});
});
it('preserves valid IndexedDB keys and reserves case zero for preflight',()=>{
 expect(receiptKey(7,0)).toEqual('7:0');
 expect(receiptKey('5','19')).toEqual('5:19');
 expect(receiptKey(5,19)).not.toBe(receiptKey(7,19));
 for(const k of [null,undefined,'',false,'guest',-1,Number.MAX_SAFE_INTEGER+1]){
  expect(()=>receiptKey(k,1)).toThrow();
  expect(()=>receiptKey(1,k)).toThrow();
 }
 expect(()=>receiptKey(0,1)).toThrow();
});

it.each(['/commerce/billing/recover','/commerce/billing/checkout','/commerce/billing/admin/subscriptions/5/check'])(
 'discards late billing results on account switch for %s',async path=>{
   const pending=deferred();
   vi.stubGlobal('fetch',vi.fn().mockReturnValueOnce(pending.promise));
   const response=request(path,path.includes('/admin/')?{}:{method:'POST',body:'{}'});
   setIdentity(bob);
   pending.finish(success({state:'open',url:'https://checkout.stripe.com/c/pay/old'}));
   await expect(response).rejects.toMatchObject({code:'session_changed'});
   expect(fetch).toHaveBeenCalledTimes(1);
 });
