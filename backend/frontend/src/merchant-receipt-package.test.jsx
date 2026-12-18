import React from 'react';
import {render,screen,fireEvent,cleanup,waitFor,act} from '@testing-library/react';
import {afterEach,beforeEach,it,expect,vi} from 'vitest';
import ReceiptInbox from '../../business_frontend/src/ReceiptInbox.jsx';
import ReceiptPackageNotifications from '../../business_frontend/src/ReceiptPackageNotifications.jsx';
const pack={program_id:'program',consumer_id:'customer',consumer_label:'customer',program_title:'Lunch Reward',required:2,remaining:2,pending_count:2,ready_for_review:true,ready_to_approve:false,currency:'RON',items:[{claim_id:'receipt-1',amount_minor:4585},{claim_id:'receipt-2',amount_minor:3948}]};
let packets,fetchMock;
beforeEach(()=>{
  vi.spyOn(document,'hidden','get').mockReturnValue(false);
  packets=[pack];
  fetchMock=vi.fn(async(url,options={})=>{
    let data;
    if(url.includes('/claims/packages/page?')){
      const params=new URL(url,'https://test.invalid').searchParams;
      const offset=Number(params.get('offset'));
      const q=(params.get('q')||'').toLowerCase();
      const filtered=packets.filter(p=>!q||p.program_title.toLowerCase().includes(q));
      data={rows:filtered.slice(offset,offset+5),count:filtered.length,next_offset:offset+5<filtered.length?offset+5:null};
    }
    else if(url.endsWith('/claims/packages'))data=packets;
    else if(url.endsWith('/evidence'))data={claim_id:url.includes('receipt-1')?'receipt-1':'receipt-2',program_title:'Lunch Reward',image_base64:'image-preview',merchant_label:'Cafe',amount_minor:4585,receipt_date:'2026-12-02',currency:'RON'};
    else if(url.endsWith('/approve')){packets=[];data={reward_awarded:true,approved_receipts:2};}
    else if(url.endsWith('/reject')){packets=[];data={reward_awarded:false,rejected_receipts:2};}
    else throw Error('Unexpected request: '+url);
    return {ok:true,status:200,json:async()=>data};
  });
  vi.stubGlobal('fetch',fetchMock);
});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();vi.useRealTimers()});
async function reviewAll(){
  fireEvent.click(await screen.findByRole('button',{name:'Review package'}));
  fireEvent.load(await screen.findByAltText('Receipt 1 for review'));
  fireEvent.click(screen.getByRole('button',{name:'Receipt checked · Next'}));
  fireEvent.load(await screen.findByAltText('Receipt 2 for review'));
  fireEvent.click(screen.getByRole('button',{name:'Receipt checked · Finish review'}));
}
it('requires viewing both submitted images before one package approval, with no receipt code input',async()=>{
  const changed=vi.fn();render(<ReceiptInbox token="test" onChange={changed}/>);
  expect(await screen.findByText('Lunch Reward')).toBeTruthy();
  expect(screen.queryByRole('textbox',{name:'Customer verification code'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Review package'}));
  expect(screen.getByRole('button',{name:'Receipt checked · Next'}).disabled).toBe(true);
  fireEvent.load(await screen.findByAltText('Receipt 1 for review'));
  fireEvent.click(screen.getByRole('button',{name:'Receipt checked · Next'}));
  fireEvent.load(await screen.findByAltText('Receipt 2 for review'));
  fireEvent.click(screen.getByRole('button',{name:'Receipt checked · Finish review'}));
  expect(fetchMock.mock.calls.some(([url])=>url.endsWith('/approve'))).toBe(false);
  fireEvent.click(screen.getByRole('button',{name:'Approve entire package'}));
  expect(await screen.findByText('Package approved. The customer voucher is now available in Core.')).toBeTruthy();
  const approval=fetchMock.mock.calls.find(([url])=>url.endsWith('/approve'));
  expect(JSON.parse(approval[1].body).claim_ids).toEqual(['receipt-1','receipt-2']);
  await waitFor(()=>expect(changed).toHaveBeenCalledTimes(1));
  expect(fetchMock.mock.calls.some(([url])=>url.includes('customer-code')||url.includes('readiness'))).toBe(false);
});
it('keeps incomplete packages in collection and prevents review',async()=>{
  packets=[{...pack,pending_count:1,items:pack.items.slice(0,1),ready_for_review:false}];
  render(<ReceiptInbox token="test"/>);
  expect(await screen.findByRole('button',{name:'Waiting for remaining receipts'})).toBeTruthy();
  expect(screen.getByRole('button',{name:'Waiting for remaining receipts'}).disabled).toBe(true);
  expect(fetchMock.mock.calls.some(([url])=>url.endsWith('/evidence'))).toBe(false);
});
it('rejects a reviewed package once and requires a reason',async()=>{
  render(<ReceiptInbox token="test"/>);await reviewAll();
  fireEvent.click(screen.getByRole('button',{name:'Reject package'}));
  expect(screen.getByRole('alert').textContent).toContain('Enter a reason');
  fireEvent.change(screen.getByRole('textbox',{name:'Reason if rejecting'}),{target:{value:'Wrong merchant'}});
  fireEvent.click(screen.getByRole('button',{name:'Reject package'}));
  expect(await screen.findByText('Package rejected. The customer can see the reason in Core.')).toBeTruthy();
  expect(fetchMock.mock.calls.some(([url])=>url.endsWith('/approve'))).toBe(false);
});
it('notifies Business when a complete package arrives',async()=>{
  vi.useFakeTimers();packets=[];
  const open=vi.fn();await act(async()=>render(<ReceiptPackageNotifications token="test" onOpen={open}/>));
  packets=[pack];await act(async()=>vi.advanceTimersByTime(20000));
  expect(screen.getByRole('status').textContent).toContain('complete receipt package is ready');
  fireEvent.click(screen.getByRole('button',{name:'1 receipt packages ready for review'}));
  expect(open).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole('status')).toBeNull();
});

it('retries the second image without losing the first review or enabling premature approval',async()=>{
  render(<ReceiptInbox token="test"/>);
  fireEvent.click(await screen.findByRole('button',{name:'Review package'}));
  fireEvent.load(await screen.findByAltText('Receipt 1 for review'));
  fetchMock.mockRejectedValueOnce(new Error('Temporary interruption'));
  fireEvent.click(screen.getByRole('button',{name:'Receipt checked · Next'}));
  fireEvent.click(await screen.findByRole('button',{name:'Retry receipt'}));
  const image=await screen.findByAltText('Receipt 2 for review');
  const finish=screen.getByRole('button',{name:'Receipt checked · Finish review'});
  expect(finish.disabled).toBe(true);
  fireEvent.load(image);
  expect(finish.disabled).toBe(false);
  fireEvent.click(finish);
  expect(screen.getByRole('button',{name:'Approve entire package'})).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([url])=>url.endsWith('receipt-1/evidence'))).toHaveLength(1);
});

it('searches and paginates the receipt queue using the current API contract',async()=>{
  packets=Array.from({length:6},(_,i)=>({...pack,consumer_id:'customer-'+i,program_title:'Program '+i}));
  render(<ReceiptInbox token="test"/>);
  expect(await screen.findByText('Program 0')).toBeTruthy();
  expect(screen.queryByText('Program 5')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Next'}));
  expect(await screen.findByText('Program 5')).toBeTruthy();
  fireEvent.change(screen.getByRole('textbox',{name:'Search receipt packages'}),{target:{value:'Program 2'}});
  fireEvent.click(screen.getByRole('button',{name:'Search'}));
  expect(await screen.findByText('Program 2')).toBeTruthy();
  expect(screen.queryByText('Program 5')).toBeNull();
  expect(fetchMock.mock.calls.some(([url])=>url.includes('offset=0&q=Program%202'))).toBe(true);
});
