import React from 'react';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,it,expect,vi} from 'vitest';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import {send} from './api';
import Membership from './Membership';
vi.mock('./api',()=>({send:vi.fn(),request:vi.fn()}));
vi.mock('./i18n',()=>({getLanguage:()=>'en',t:s=>s}));
afterEach(()=>{cleanup();vi.resetAllMocks()});
function mount(overrides={},plan='plus'){
  const membership={plan,source:'stripe',payment_available:true,
    billing:{has_subscription:true,mode:'live',status:'active',can_change_plan:true,...overrides},
    plans:{free:{},plus:{stripe_ready:true},business:{stripe_ready:true}}};
  render(<MemoryRouter><Context.Provider value={{user:{id:4},membership,refreshMembership:vi.fn()}}><Membership/></Context.Provider></MemoryRouter>);
}
const button=name=>screen.getByRole('button',{name});
const preview={plan:'business',quote_id:'q',expires_at:Math.floor(Date.now()/1000)+300,credit_minor:-1000,
  charge_minor:2000,due_minor:1000,renewal_minor:3999,renewal_at:2000000000,currency:'ron',downgrade:false};
it('lets a live paid member review Stripe totals and explicitly confirm',async()=>{
  mount();
  send.mockResolvedValueOnce({preview}).mockResolvedValueOnce({activation:'after_verified_payment'});
  fireEvent.click(button('Review upgrade'));
  const confirm=await screen.findByRole('button',{name:'Upgrade and pay 10.00 RON'});
  expect(send).toHaveBeenCalledTimes(1);
  expect(send).toHaveBeenCalledWith('/commerce/billing/change-plan',{plan:'business',language:'en'});
  expect(screen.getByText('-10.00 RON')).toBeTruthy();
  expect(screen.getByText(/39.99 RON/)).toBeTruthy();
  fireEvent.click(confirm);
  await waitFor(()=>expect(send).toHaveBeenLastCalledWith('/commerce/billing/change-plan',
    {plan:'business',language:'en',confirm:true,quote_id:'q',confirm_downgrade:false}));
  expect(await screen.findByText('Checking payment with Stripe…')).toBeTruthy();
});
it('does not silently resume cancellation or charge through a disabled upgrade',()=>{
  mount({can_change_plan:false,cancel_at_period_end:true});
  expect(button('Review upgrade').disabled).toBe(true);
  expect(button('Resume subscription')).toBeTruthy();
  expect(send).not.toHaveBeenCalled();
});
it('offers a zero-due, cancellable downgrade preview',async()=>{
  mount({},'business');
  send.mockResolvedValueOnce({preview:{...preview,plan:'plus',downgrade:true,due_minor:0,renewal_minor:1999}});
  fireEvent.click(button('Review downgrade'));
  expect(await screen.findByText('0.00 RON')).toBeTruthy();
  fireEvent.click(button('Back'));
  expect(send).toHaveBeenCalledTimes(1);
});

it('compares saved expense report editing across all three plans',()=>{
  mount();
  for(const key of ['plus','business']){
    expect(document.querySelector('[data-plan="'+key+'"]').textContent).toContain('Edit saved expense reports without using another report credit');
  }
  expect(document.querySelector('[data-plan="free"]').textContent).toContain('Editing requires Plus or Pro.');
});
it('opens Stripe Checkout for a Free Android user only after an explicit selection',async()=>{
  const open=vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal('pruvsStripe',open);
  try{
    send.mockResolvedValue({checkout_url:'https://checkout.stripe.com/c/pay/demo'});
    mount({has_subscription:false,status:'none'},'free');
    expect(send).not.toHaveBeenCalled();
    fireEvent.click(screen.getAllByRole('button',{name:'Subscribe with Stripe'})[0]);
    await waitFor(()=>expect(open).toHaveBeenCalledWith('https://checkout.stripe.com/c/pay/demo'));
    expect(send).toHaveBeenCalledWith('/commerce/billing/checkout',{plan:'plus',language:'en'});
  }finally{vi.unstubAllGlobals()}
});
