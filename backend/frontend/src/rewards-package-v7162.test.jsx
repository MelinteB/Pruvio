import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import Rewards from './Rewards';
import {request,send} from './api';

vi.mock('./api',()=>({
  request:vi.fn(),send:vi.fn(),money:(amount,unit='RON')=>`${Number(amount||0).toFixed(2)} ${unit}`
}));
vi.mock('./common',()=>({
  Title:({title,children})=><header><h1>{title}</h1>{children}</header>,
  Panel:({title,children})=><section><h2>{title}</h2>{children}</section>,
  Message:({children})=><div role="alert">{children}</div>,
  Spinner:()=> <span>Loading</span>,
  useApp:()=>({user:{id:123}}),
}));
vi.mock('./CustomerReceiptCode',()=>({
  default:({caseId,existingClaim})=><div data-testid="receipt-qr">
    Receipt QR {caseId}: {existingClaim?.status||'new'}
  </div>
}));
vi.mock('./ReceiptSubmission',()=>({default:()=>null}));

const id='12345678-1234-4234-9234-1234567890ab';
const receiptA='a'.repeat(64);
const receiptB='b'.repeat(64);
const offer={
  merchant_name:'Bistro Central',receipt_pilot_allowed:true,
  store:{name:'Bistro Central',address:'Bucharest'},
  program:{id,title:'Three visits',status:'published',stamps_required:3,reward_minor:2000,currency:'RON'},
};
function setup({claimsFail=false,rewards=[],pendingCount=1,voucherPurchases={rows:[],totals:[],count:0,next_offset:null}}={}){
  request.mockImplementation(async path=>{
    if(path==='/loyalty/status')return {
      enabled:true,receipt_claims_enabled:true,receipt_v06_enabled:true,
      claims_read_enabled:true,customer_codes_v12_enabled:true,
    };
    if(path==='/loyalty/memberships')return {memberships:[
      {program_id:id,stamps:0,title:'Three visits',stamps_required:3,status:'published'},
    ]};
    if(path==='/loyalty/wallet')return {memberships:[
      {program_id:id,stamps:0,title:'Three visits',stamps_required:3,status:'published'},
    ],rewards};
    if(path==='/loyalty/offers')return [offer];
    if(path==='/loyalty/promotions')return [];
    if(path==='/loyalty/redemptions')return [];
    if(path==='/loyalty/voucher-purchases?offset=0')return voucherPurchases;
    if(path==='/loyalty/receipts')return {receipts:[
      {case_id:14,merchant_name:'Bistro Central',receipt_total:34.50,currency:'RON',receipt_ref:receiptA},
      {case_id:15,merchant_name:'Bistro Central',receipt_total:41.00,currency:'RON',receipt_ref:receiptB},
    ]};
    if(path==='/loyalty/claims'){
      if(claimsFail)throw new Error('Claims unavailable');
      return Array.from({length:pendingCount},(_,i)=>({claim_id:'claim-'+i,receipt_ref:i===0?receiptA:i===1?receiptB:'c'.repeat(64),program_id:id,status:'pending',amount_minor:3450}));
    }
    throw new Error('Unexpected API request: '+path);
  });
  send.mockResolvedValue({left:true});
}
function mount(){
  render(<MemoryRouter><Rewards/></MemoryRouter>);
  fireEvent.click(screen.getByRole('button',{name:'My wallet'}));
}
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.resetAllMocks();vi.useRealTimers()});

describe('Core v7.1.62 loyalty receipt package correction',()=>{
  it('lists linked receipts with one campaign-level verification action',async()=>{
    setup();mount();
    expect(await screen.findByText('Receipts linked to this campaign')).toBeTruthy();
    expect(screen.getByText('1 awaiting package review · 2 receipt slots remaining')).toBeTruthy();
    expect(screen.getByText('Add a receipt to this campaign')).toBeTruthy();
    expect(screen.getByTestId('receipt-qr').textContent).toContain('15: new');
    expect(screen.getByRole('combobox',{name:'Purchase receipt'}).textContent).toContain('New purchase');
    expect(screen.getByText('View saved receipt')).toBeTruthy();
  });
  it('shows a completed package under review without receipt QR or early voucher actions',async()=>{
    setup({pendingCount:3});mount();
    expect(await screen.findByText('Under review')).toBeTruthy();
    expect(screen.getByText(/Your complete receipt package is under merchant review/)).toBeTruthy();
    expect(screen.queryByTestId('receipt-qr')).toBeNull();
    expect(screen.queryByRole('button',{name:'Show checkout QR'})).toBeNull();
    expect(send).not.toHaveBeenCalled();
  });
  it('updates from merchant review to one available voucher and displays its QR only after approval',async()=>{
    vi.useFakeTimers();vi.spyOn(document,'hidden','get').mockReturnValue(false);
    setup({pendingCount:3});const initial=request.getMockImplementation();let approved=false;
    request.mockImplementation(async path=>{
      if(approved&&path==='/loyalty/claims')return [];
      if(approved&&path==='/loyalty/wallet')return {memberships:[{program_id:id,stamps:0,title:'Three visits',stamps_required:3,status:'published'}],rewards:[{id:'earned-voucher',program_id:id,status:'available'}]};
      return initial(path);
    });
    await act(async()=>render(<MemoryRouter><Rewards/></MemoryRouter>));
    await act(async()=>fireEvent.click(screen.getByRole('button',{name:'My wallet'})));
    expect(screen.getByText('Under review')).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Show checkout QR'})).toBeNull();
    approved=true;await act(async()=>vi.advanceTimersByTime(15000));
    fireEvent.click(screen.getByRole('button',{name:/Available vouchers/}));
    expect(screen.getByRole('button',{name:'Show checkout QR'})).toBeTruthy();
    expect(send).not.toHaveBeenCalled();
    send.mockResolvedValue({reward_id:'earned-voucher',code:'VOUCHER123',expires_at:new Date(Date.now()+600000).toISOString()});
    await act(async()=>fireEvent.click(screen.getByRole('button',{name:'Show checkout QR'})));
    expect(send).toHaveBeenCalledWith('/loyalty/rewards/earned-voucher/reserve');
    expect(screen.getByTitle('One-time voucher QR code')).toBeTruthy();
    expect(screen.getByText('VOUCHER123')).toBeTruthy();
    expect(screen.getByRole('dialog').open).toBe(true);
    expect(request).not.toHaveBeenCalledWith('/loyalty/redemptions');
    const before=request.mock.calls.length;
    await act(async()=>vi.advanceTimersByTime(10000));
    expect(request.mock.calls.slice(before)).toEqual([['/loyalty/wallet']]);
    expect(screen.queryByRole('dialog')).toBeNull();
  });
  it('lets the customer renew an expired voucher instead of reopening its stale code',async()=>{
    setup({rewards:[{id:'expired-voucher',program_id:id,status:'reserved',code:'STALECODE12',
      reserved_until:new Date(Date.now()-1000).toISOString()}]});mount();
    fireEvent.click(await screen.findByRole('button',{name:/Available vouchers/}));
    expect(await screen.findByText('Voucher expired')).toBeTruthy();
    expect(screen.getByText(/This voucher expired/)).toBeTruthy();
    expect(screen.queryByText('STALECODE12')).toBeNull();
    expect(screen.queryByRole('button',{name:'Open voucher'})).toBeNull();
    expect(send).not.toHaveBeenCalled();
    send.mockResolvedValue({reward_id:'expired-voucher',code:'FRESHCODE12',
      expires_at:new Date(Date.now()+600000).toISOString()});
    await act(async()=>fireEvent.click(screen.getByRole('button',{name:'Generate new checkout QR'})));
    expect(send).toHaveBeenCalledWith('/loyalty/rewards/expired-voucher/reserve');
    expect(screen.getByTitle('One-time voucher QR code')).toBeTruthy();
    expect(screen.getByText('FRESHCODE12')).toBeTruthy();
  });
  it('warns before leaving and never submits without explicit confirmation',async()=>{
    setup();mount();
    expect(await screen.findByText('Receipts linked to this campaign')).toBeTruthy();
    const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
    fireEvent.click(screen.getByRole('button',{name:'Leave program'}));
    expect(confirm).toHaveBeenCalled();
    expect(confirm.mock.calls[0][0]).toContain('cannot be reused');
    expect(send).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button',{name:'Leave program'}));
    await waitFor(()=>expect(send).toHaveBeenCalledWith(
      '/loyalty/programs/'+id+'/leave',{confirm_forfeit:true}
    ));
  });
  it('does not offer new QR creation when receipt status cannot be verified',async()=>{
    setup({claimsFail:true});mount();
    expect(await screen.findByText(/Receipt status could not be loaded/)).toBeTruthy();
    expect(screen.queryByTestId('receipt-qr')).toBeNull();
    expect(screen.getByRole('button',{name:'Leave program'}).disabled).toBe(true);
  });
  it('keeps rewards categories in separate views and explains an earned reward',async()=>{
    setup({rewards:[{id:'reward-01',program_id:id,status:'available'}]});mount();
    expect(await screen.findByText('Receipts linked to this campaign')).toBeTruthy();
    expect(screen.queryByText('Ready to use')).toBeNull();
    expect(screen.queryByText(/receipt slots remaining/)).toBeNull();
    expect(screen.getByRole('button',{name:'View available vouchers'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/Available vouchers/}));
    expect(await screen.findByText('Ready to use')).toBeTruthy();
    expect(screen.getByText('20.00 RON discount')).toBeTruthy();
    expect(screen.getByText('Show the checkout QR to the merchant before you pay.')).toBeTruthy();
    expect(screen.queryByRole('button',{name:/Purchase history/})).toBeNull();
    const mainNav=screen.getByRole('navigation',{name:'Rewards views'});
    expect(mainNav.contains(screen.getByRole('button',{name:'Voucher purchases'}))).toBe(true);
    expect(screen.queryByRole('button',{name:'Saved receipts'})).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:/Voucher purchases/}));
    expect(await screen.findByText('No redeemed discounts yet.')).toBeTruthy();
    expect(screen.queryByText('Loyalty progress')).toBeNull();
    expect(screen.queryByRole('navigation',{name:'Wallet categories'})).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'My wallet'}));
    expect(await screen.findByText('Receipts linked to this campaign')).toBeTruthy();
  });
});

it('shows actual lifetime voucher savings by currency, not the current voucher value or visible rows only',async()=>{
 setup({rewards:[{id:'unused',program_id:id,status:'available'}],voucherPurchases:{count:120,next_offset:50,totals:[{currency:'RON',count:119,discount_minor:15500,sale_amount_minor:80000},{currency:'EUR',count:1,discount_minor:500,sale_amount_minor:2000}],rows:[{id:'used',program_store_name:'Bistro Central',created_at:'2026-12-15T10:00:00Z',currency:'RON',discount_minor:2000,sale_amount_minor:10000,sale_reference:'sale-1'}]}});
 mount();fireEvent.click(await screen.findByRole('button',{name:/Voucher purchases/}));
 expect(await screen.findByText('155.00 RON')).toBeTruthy();
 expect(screen.getByText('5.00 EUR')).toBeTruthy();
 expect(screen.getByText('−20.00 RON')).toBeTruthy();
 expect(screen.queryByText('Ready to use')).toBeNull();
 expect(screen.getByText('120 confirmed voucher purchases')).toBeTruthy();
});
