import React from 'react';
import {it,expect,vi,beforeEach,afterEach} from 'vitest';
import {render,cleanup,screen,fireEvent} from '@testing-library/react';
import {uploadFile,setIdentity} from './api';
import ScanProgress from './ScanProgress';

let calls,signal,controller,file;
beforeEach(()=>{
 vi.useFakeTimers();
 controller=new AbortController();signal=controller.signal;
 setIdentity({user:{id:5},csrf:'original'});
 calls=[];file=new File(['sample'],'receipt.jpg');
 vi.stubGlobal('XMLHttpRequest',class {
  upload={};headers={};
  open(){}
  setRequestHeader(k,v){this.headers[k]=v}
  getResponseHeader(k){return this.response[k]}
  send(body){this.body=body;calls.push(this)}
  abort(){this.onabort()}
  finish(status,headers={},data={}){
   this.status=status;this.response=headers;this.responseText=JSON.stringify(data);this.onload();
  }
 });
});
afterEach(()=>{cleanup();vi.useRealTimers();vi.unstubAllGlobals();setIdentity(null)});
const busy={'X-Pruvs-Scan-State':'not-started','Retry-After':'10'};
it('retries once after confirmed refusal and preserves the reviewed submission',async()=>{
 const onWait=vi.fn();
 const result=uploadFile(file,vi.fn(),signal,{onWait,review:{total:31},useCredits:true});
 calls[0].finish(503,busy);
 await vi.advanceTimersByTimeAsync(9999);
 expect(calls).toHaveLength(1);
 expect(onWait).toHaveBeenCalled();
 await vi.advanceTimersByTimeAsync(4000);
 expect(calls).toHaveLength(2);
 expect(calls[1].body.get('review')).toEqual(calls[0].body.get('review'));
 expect(calls[1].headers).toEqual(calls[0].headers);
 calls[1].finish(200,{},{case_id:22});
 expect(await result).toEqual({case_id:22});
});
it('does not retry a second refusal',async()=>{
 const result=uploadFile(file,vi.fn(),signal);
 calls[0].finish(503,busy);
 await vi.advanceTimersByTimeAsync(14000);
 calls[1].finish(503,busy);
 await expect(result).rejects.toMatchObject({status:503});
 expect(calls).toHaveLength(2);
});
it.each(['timeout','error','generic503','limit','disconnect','cancel','account','leave'])('stops safely on %s',async reason=>{
 let active=true;
 const result=uploadFile(file,vi.fn(),signal,{canRetry:()=>active}).catch(e=>e);
 if(reason==='timeout')calls[0].ontimeout();
 else if(reason==='error')calls[0].onerror();
 else if(reason==='generic503')calls[0].finish(503,{'Retry-After':'10'});
 else if(reason==='limit')calls[0].finish(402,busy);
 else if(reason==='disconnect')calls[0].finish(0);
 else{
  calls[0].finish(503,busy);
  await vi.advanceTimersByTimeAsync(500);
  if(reason==='cancel')controller.abort();
  if(reason==='account')setIdentity({user:{id:8},csrf:'changed'});
  if(reason==='leave')active=false;
 }
 await vi.advanceTimersByTimeAsync(30000);
 expect(await result).toBeInstanceOf(Error);
 expect(calls).toHaveLength(1);
});
it('shows a cancellable Romanian wait instead of OCR progress',()=>{
 const cancel=vi.fn();
 render(<ScanProgress ro upload={100} retryIn={10} cancel={cancel}/>);
 expect(screen.getByText('10 s')).toBeTruthy();
 expect(screen.queryByRole('progressbar')).toBeNull();
 fireEvent.click(screen.getByRole('button'));
 expect(cancel).toHaveBeenCalledOnce();
});
