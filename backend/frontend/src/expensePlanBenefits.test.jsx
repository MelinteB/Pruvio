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
it('compares saved expense report editing across all three plans',()=>{
  mount();
  for(const key of ['plus','business']){
    expect(document.querySelector('[data-plan="'+key+'"]').textContent).toContain('Edit saved expense reports without using another report credit');
  }
  expect(document.querySelector('[data-plan="free"]').textContent).toContain('Editing requires Plus or Pro.');
});
