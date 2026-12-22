import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {reviewExpenses} from './expenseReview';
import {ExpenseNew, ExpenseView} from './Expenses';
import {Context} from './common';
import {request,send} from './api';

vi.mock('./api',()=>({request:vi.fn(),send:vi.fn(),money:(a,c)=>a+' '+c,headers:vi.fn()}));
const receipt={kind:'receipt',source_id:1,case_id:1,date:'2026-12-01',eligible:true,available_amount:'125.20',currency:'RON'};
const bill={...receipt,kind:'bill',source_id:2,available_amount:'25.10'};
const groups=[{case_id:1,title:'Acme',receipt,bills:[bill]}];
const item={...receipt,claimed_amount:'50.05',paid_by:'employee',expense_date:receipt.date};
afterEach(()=>{cleanup();vi.resetAllMocks()});
it('keeps company-paid costs out of the employee balance and isolates currencies',()=>{
 const euro={...receipt,case_id:2,source_id:3,currency:'EUR'};
 const result=reviewExpenses([item,{...item,source_id:3,paid_by:'company'}],[...groups,{receipt:euro,bills:[]}],{advance_amount:'80',advance_currency:'RON'});
 expect(result.rows).toEqual([{currency:'RON',total:5005,advance:8000,employee:5005,vat:0},{currency:'EUR',total:5005,advance:0,employee:0,vat:0}]);
});
it('blocks invalid VAT, overclaims, precision, dates and unmatched advances',()=>{
 for(const patch of [{vat_amount:'50.06'},{claimed_amount:'125.21'},{claimed_amount:'1.234'},{expense_date:''}])
   expect(reviewExpenses([{...item,...patch}],groups,{}).error).toBeTruthy();
 expect(reviewExpenses([item],groups,{advance_currency:'EUR',advance_amount:'10'}).error).toBeTruthy();
 expect(reviewExpenses([item],groups,{departure_date:'2026-12-01',return_date:'2026-11-30'}).error).toBeTruthy();
});
it('selects the sole company, replaces the receipt with the share and requires explicit credits',async()=>{
 request.mockImplementation(async path=>path.endsWith('companies')?[{id:7,name:'Atlas'}]:path.includes('/tree')?{rows:groups}:[]);
 send.mockResolvedValue({id:42});
 render(<MemoryRouter><Context.Provider value={{membership:{usage:{expense_report:{used:1,allowance:1,remaining:0,extra_pc:7}},credits:10}}}><ExpenseNew/></Context.Provider></MemoryRouter>);
 await screen.findByText('Acme');
 fireEvent.change(screen.getByLabelText('Business purpose'),{target:{value:'Site visit'}});
 fireEvent.change(screen.getByLabelText('Report title'),{target:{value:'Trip'}});
 fireEvent.click(screen.getByRole('button',{name:'2. Receipts'}));
 fireEvent.click(screen.getByText('Entire receipt'));
 fireEvent.click(screen.getByText('My split share'));
 expect(screen.getAllByLabelText(/Claim amount/)).toHaveLength(1);
 fireEvent.click(screen.getByRole('button',{name:'3. Review'}));
 const submit=screen.getByRole('button',{name:'Generate expense report'});
 expect(submit.disabled).toBe(true);
 fireEvent.click(screen.getByText(/7 PC/).querySelector('input'));
 fireEvent.click(submit);
 await waitFor(()=>expect(send).toHaveBeenCalledOnce());
 const [,payload,,options]=send.mock.calls[0];
 expect(payload.company_id).toBe(7);
 expect(payload.items.map(i=>i.kind)).toEqual(['bill']);
 expect(options.headers['X-Pruvs-Use-Credits']).toBe('true');
});
it('renders snapshot logo and a public Core QR without a receipt link',async()=>{
 request.mockResolvedValue({id:1,title:'Demo',company:{name:'Acme',logo_data:'data:image/png;base64,QQ=='},details:{},items:[],totals:{},created_at:'2026-12-10'});
 render(<MemoryRouter><ExpenseView/></MemoryRouter>);
 expect((await screen.findByAltText('Company logo')).getAttribute('src')).toContain('data:image/png');
 const link=screen.getByRole('link',{name:'Open Pruvs Core'});
 expect(link.href).toBe('https://pruvs.io/');
 expect(link.querySelector('svg')).toBeTruthy();
});
