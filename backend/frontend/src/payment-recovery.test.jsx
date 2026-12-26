import React from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {render,fireEvent,screen,cleanup} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import Membership from './Membership';
import {send} from './api';

vi.mock('./api',()=>({send:vi.fn(),request:vi.fn()}));
vi.mock('./Motion',()=>({Mark:()=>null}));
vi.mock('./i18n',()=>({t:s=>s,getLanguage:()=> 'en'}));
const account=vi.hoisted(()=>({billing:{}}));
vi.mock('./common',()=>({Message:({children,error})=>children||error||null,
 useApp:()=>({user:{id:5},membership:{payment_available:true,plan:'free',billing:account.billing,plans:{plus:{stripe_ready:true},business:{stripe_ready:true}}},refreshMembership:async()=>{}})}));
afterEach(()=>{cleanup();account.billing={};vi.resetAllMocks()});
function show(){
 render(<MemoryRouter initialEntries={['/account?stripe=success&session_id=untrusted']}><Membership/></MemoryRouter>);
}
it('checks only the authenticated account once despite a double click',async()=>{
 send.mockResolvedValue({state:'open',url:'https://checkout.stripe.com/c/pay/test'});
 show();
 expect(send).not.toHaveBeenCalled();
 const button=screen.getByText('Check payment');
 fireEvent.click(button);fireEvent.click(button);
 expect(await screen.findByText('Continue on Stripe')).toBeTruthy();
 await new Promise(resolve=>setTimeout(resolve,450));
 expect(send).toHaveBeenCalledTimes(1);
 expect(send).toHaveBeenCalledWith('/commerce/billing/recover');
});
it.each(['pending','verified','review','expired','none'])('does not redirect for %s',async state=>{
 send.mockResolvedValue({state,url:'https://checkout.stripe.com/c/pay/test'});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText(/Waiting for Stripe confirmation|Payment verified|Payment could not be confirmed|previous checkout has expired|No unfinished checkout/);
 expect(screen.queryByText('Continue on Stripe')).toBeNull();
});
it('does not offer an untrusted destination',async()=>{
 send.mockResolvedValue({state:'invoice',url:'https://invoice.stripe.com.invalid/'});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText('An existing invoice requires payment.');
 expect(screen.queryByText('Continue on Stripe')).toBeNull();
});

it('checks after return and offers authentication on the existing invoice',async()=>{
 send.mockResolvedValue({state:'authenticate',url:'https://invoice.stripe.com/i/test'});
 show();
 await screen.findByText('Confirm with bank');
 expect(send).toHaveBeenCalledTimes(1);
 expect(send).toHaveBeenCalledWith('/commerce/billing/recover');
});
it('does not send an authentication request to Checkout',async()=>{
 send.mockResolvedValue({state:'authenticate',url:'https://checkout.stripe.com/c/pay/test'});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText(/Your bank needs/);
 expect(screen.queryByText('Confirm with bank')).toBeNull();
});
it('rechecks pending payment and stops after confirmation',async()=>{
 send.mockResolvedValueOnce({state:'pending'}).mockResolvedValueOnce({state:'verified'});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText(/Payment verified/,{},{timeout:4200});
 expect(send).toHaveBeenCalledTimes(2);
});
it('keeps a failed check in review',async()=>{
 send.mockRejectedValue(new Error('offline'));
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText(/Payment could not be confirmed/);
 expect(screen.queryByText('Continue on Stripe')).toBeNull();
});

it.each(['reconcile','payment_required'])('automatically checks %s without a return URL',async verification_status=>{
 account.billing={has_subscription:true,status:'active',verification_status};
 send.mockResolvedValue({state:'verified'});
 render(<MemoryRouter initialEntries={['/account']}><Membership/></MemoryRouter>);
 await screen.findByText(/Payment verified/,{},{timeout:3000});
 expect(send).toHaveBeenCalledTimes(1);
 expect(send).toHaveBeenCalledWith('/commerce/billing/recover');
});
it('does not request payment recovery for verified plans',async()=>{
 account.billing={has_subscription:true,status:'active',verification_status:'verified',can_change_plan:true};
 render(<MemoryRouter initialEntries={['/account']}><Membership/></MemoryRouter>);
 await new Promise(resolve=>setTimeout(resolve,500));
 expect(send).not.toHaveBeenCalled();
});

it('allows a different plan after leaving Stripe without sending a cancellation from the URL',async()=>{
 send.mockResolvedValueOnce({state:'open',url:'https://checkout.stripe.com/c/pay/test'})
     .mockRejectedValueOnce(new Error('offline'));
 render(<MemoryRouter initialEntries={['/account?stripe=cancelled']}><Membership/></MemoryRouter>);
 expect(screen.getByText('Compare plans')).toBeTruthy();
 expect(send).not.toHaveBeenCalled();
 fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText('Continue on Stripe');
 fireEvent.click(screen.getAllByText('Subscribe with Stripe')[0]);
 expect(send).toHaveBeenLastCalledWith('/commerce/billing/checkout',{plan:'plus',language:'en'});
 await screen.findByText(/offline/);
});

it('shows only the outstanding renewal balance and Stripe retry time',async()=>{
 send.mockResolvedValue({state:'invoice',url:'https://invoice.stripe.com/i/renew',
    renewal:{ron_minor:1299,retry_at:Math.floor(Date.now()/1000)+86400}});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText('Review renewal invoice');
 expect(screen.getByText(/12.99 RON/)).toBeTruthy();
 expect(screen.getByText(/Next automatic payment attempt/)).toBeTruthy();
});
it('hides obsolete retry times and clears the invoice after payment',async()=>{
 send.mockResolvedValueOnce({state:'authenticate',url:'https://invoice.stripe.com/i/renew',
    renewal:{ron_minor:1999,retry_at:1}}).mockResolvedValueOnce({state:'verified'});
 show();fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText('Confirm with bank');
 expect(screen.queryByText(/Next automatic payment attempt/)).toBeNull();
 fireEvent.click(screen.getByText('Check payment'));
 await screen.findByText(/Payment verified/);
 expect(screen.queryByText('Subscription renewal')).toBeNull();
 expect(screen.queryByText('Confirm with bank')).toBeNull();
});

it('opens an existing bank challenge through the mobile browser only on request',async()=>{
 const url='https://invoice.stripe.com/i/continuation';
 const open=vi.fn().mockResolvedValue(undefined);
 vi.stubGlobal('pruvsStripe',open);
 try {
  send.mockResolvedValue({state:'authenticate',url});
  show();fireEvent.click(screen.getByText('Check payment'));
  const button=await screen.findByText('Confirm with bank');
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(button);
  await vi.waitFor(()=>expect(open).toHaveBeenCalledWith(url));
  expect(open).toHaveBeenCalledTimes(1);
  expect(send).toHaveBeenCalledTimes(1);
 } finally {vi.unstubAllGlobals()}
});
