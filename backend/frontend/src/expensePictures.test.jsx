import React from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter,Routes,Route} from 'react-router-dom';
import {Context} from './common';
import {setLanguage} from './i18n';
import {ExpenseView,ExpenseNew} from './Expenses';
import {request,send} from './api';

vi.mock('./api',()=>({headers:()=>({'X-Pruvs-User':'9'}),request:vi.fn(),send:vi.fn(),money:(a,c)=>a+' '+c}));
vi.mock('./localReceipts',()=>({getLocalReceipt:async()=>null}));
afterEach(()=>{cleanup();vi.clearAllMocks();vi.unstubAllGlobals();setLanguage('en');vi.restoreAllMocks()});
it('shows only owned images and requests both PDFs in the selected language',async()=>{
  setLanguage('ro');
  const item={case_id:7,merchant:'Demo',kind:'receipt',expense_date:'2026-12-10',currency:'RON',claimed_amount:'10',category:'other',source_url:'/receipt/7',can_view_scan:true};
  request.mockResolvedValue({id:11,title:'Test',company:{name:'Acme'},items:[item,{...item,case_id:99,kind:'bill',can_view_scan:false}],totals:{},details:{},created_at:'2026-12-10'});
  const fetcher=vi.fn(async path=>({ok:true,blob:async()=>new Blob(['sample'],{type:path.includes('/pdf')?'application/pdf':'image/png'})}));
  vi.stubGlobal('fetch',fetcher);
  vi.stubGlobal('pruvsReceiptSaver',{openReport:async()=>({})});
  const OldURL=globalThis.URL;
  vi.stubGlobal('URL',class extends OldURL{static createObjectURL(){return 'blob:test'} static revokeObjectURL(){}});
  render(<MemoryRouter initialEntries={["/expenses/11"]}><Routes><Route path="/expenses/:id" element={<Context.Provider value={{user:{id:9}}}><ExpenseView/></Context.Provider>}/></Routes></MemoryRouter>);
  expect((await screen.findByAltText('Imagine bon 1')).getAttribute('src')).toBe('blob:test');
  expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/v1/receipts/7/original']);
  fireEvent.click(screen.getByText('Descarcă PDF cu documente'));
  await waitFor(()=>expect(screen.getByText('Descarcă rezumatul PDF').disabled).toBe(false));
  fireEvent.click(screen.getByText('Descarcă rezumatul PDF'));
  await waitFor(()=>expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/v1/receipts/7/original',
    '/api/v1/expenses/reports/11/pdf?lang=ro&scans=true','/api/v1/expenses/reports/11/pdf?lang=ro&scans=false']));
});

it('explains Free storage and accepts a local picture without requesting an original',async()=>{
  setLanguage('ro');
  const item={case_id:7,merchant:'Demo',kind:'receipt',expense_date:'2026-12-10',currency:'RON',claimed_amount:'10',category:'other',source_url:'/receipt/7',can_view_scan:true};
  request.mockResolvedValue({id:11,title:'Test',company:{name:'Acme'},items:[item],totals:{},details:{},created_at:'2026-12-10'});
  const fetcher=vi.fn();
  vi.stubGlobal('fetch',fetcher);
  const OldURL=globalThis.URL;
  vi.stubGlobal('URL',class extends OldURL{static createObjectURL(){return 'blob:device'} static revokeObjectURL(){}});
  render(<MemoryRouter initialEntries={["/expenses/11"]}><Routes><Route path="/expenses/:id" element={<Context.Provider value={{user:{id:9},membership:{plan:'free'}}}><ExpenseView/></Context.Provider>}/></Routes></MemoryRouter>);
  const input=await screen.findByLabelText('Adaugă fotografia #1');
  expect(screen.queryByText('Editează decontul')).toBeNull();
  expect(screen.getByText('Editează deconturile cu Plus sau Pro').getAttribute('href')).toBe('/subscription');
  expect(screen.getByText('Descarcă rezumatul PDF').disabled).toBe(false);
  expect(screen.getAllByText(/nu se păstrează în cloud/).length).toBeGreaterThan(0);
  fireEvent.change(input,{target:{files:[new File(['test'],'bon.png',{type:'image/png'})]}});
  expect((await screen.findByAltText('Imagine bon 1')).getAttribute('src')).toBe('blob:device');
  fireEvent.click(screen.getByText('Elimină fotografia'));
  expect(screen.queryByAltText('Imagine bon 1')).toBeNull();
  expect(fetcher).not.toHaveBeenCalled();
});

it('guides corrections and transfers a device photo to the sorted report without uploading it',async()=>{
  setLanguage('en');
  const OldURL=globalThis.URL;
  vi.stubGlobal('URL',class extends OldURL{static createObjectURL(){return 'blob:draft'} static revokeObjectURL(){}});
  const receipt={kind:'receipt',source_id:7,case_id:7,eligible:true,currency:'EUR',available_amount:'10',merchant:'Cafe',date:'2026-12-06',can_view_scan:true,has_original:false,source_url:'/receipt/7'};
  const item={...receipt,expense_date:'2026-12-03',claimed_amount:'10',category:'other'};
  request.mockImplementation(async url=>{
    if(url==='/expenses/companies')return [{id:1,name:'Acme'}];
    if(url==='/expenses/trip-profiles')return [{id:2,company_id:1,name:'Trip',defaults:{departure_date:'2026-12-01',return_date:'2026-12-11'},enabled_fields:['purpose','departure_date','return_date'],required_fields:['purpose']}];
    if(url.startsWith('/expenses/sources/tree?'))return {rows:[{case_id:7,title:'Cafe',receipt,bills:[]}],has_more:false};
    if(url==='/expenses/reports/11')return {id:11,title:'Test',company:{name:'Acme'},items:[item],totals:{},details:{},created_at:'2026-12-10'};
    throw Error(url);
  });
  send.mockResolvedValue({id:11,total:'50',quotes:{}});
  render(<MemoryRouter initialEntries={['/expenses/new']}><Context.Provider value={{user:{id:9},membership:{plan:'free'}}}><Routes>
    <Route path="/expenses/new" element={<ExpenseNew/>}/><Route path="/expenses/:id" element={<ExpenseView/>}/>
  </Routes></Context.Provider></MemoryRouter>);
  const trip=await screen.findByLabelText('Company trip profile');
  await waitFor(()=>expect(trip.disabled).toBe(false));
  const change=(name,value)=>fireEvent.change(screen.getByLabelText(name),{target:{value}});
  change('Company trip profile','2');
  expect(screen.getByLabelText('From date').value).toBe('2026-12-01');
  expect(screen.getByLabelText('To date').value).toBe('2026-12-11');
  fireEvent.click(screen.getByText('3. Review'));
  const generate=screen.getByText('Generate expense report');
  await waitFor(()=>expect(generate.disabled).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:/Fill in .*Business purpose.*Go to field/}));
  expect(document.activeElement.id).toBe('trip-purpose');
  expect(document.getElementById('expense-issue').textContent).toContain('Business purpose');
  const purpose=screen.getByLabelText('Business purpose');
  expect(purpose.value).toBe('');
  fireEvent.keyDown(purpose,{key:'Tab'});
  expect(purpose.value).toBe('Meet the client to review the project');
  change('Business purpose','Meeting');
  const title=screen.getByLabelText('Report title');
  fireEvent.touchEnd(title);fireEvent.touchEnd(title);
  expect(title.value).toContain('Meeting');
  change('Report title','Test');
  fireEvent.click(screen.getByText('2. Receipts'));
  fireEvent.click(screen.getByRole('checkbox',{name:/Entire receipt/}));
  change('Expense date','');
  fireEvent.click(screen.getByText('3. Review'));
  fireEvent.click(generate);
  expect(document.activeElement.id).toBe('date-receipt:7');
  expect(send).not.toHaveBeenCalled();
  change('Expense date','2026-12-03');
  fireEvent.change(screen.getByLabelText('Add photo #1'),{target:{files:[new File(['test'],'bon.png',{type:'image/png'})]}});
  fireEvent.click(screen.getByText('3. Review'));
  fireEvent.click(screen.getByText('Currency setup'));
  fireEvent.click(screen.getByText('Preview rates'));
  await waitFor(()=>expect(send.mock.calls[0][1].items[0].expense_date).toBe('2026-12-03'));
  change('Exchange rate date','fixed');
  change('Select a rate date','2025-12-01');
  fireEvent.click(screen.getByText('Done'));
  fireEvent.click(generate);
  await screen.findByText('Receipt images');
  expect(send.mock.calls[1][1].fx_settings.rate_date).toBe('2025-12-01');
  expect(send.mock.calls[1][1].items[0].expense_date).toBe('2026-12-03');
  expect(JSON.stringify(send.mock.calls)).not.toContain('bon.png');
  expect((await screen.findByAltText('Receipt image 1')).getAttribute('src')).toBe('blob:draft');
  fireEvent.click(screen.getAllByRole('button',{name:'Cafe'})[0]);
  expect(document.activeElement.id).toBe('report-photo-1');
});

it('opens a missing paid receipt directly beyond the first eight images',async()=>{
  setLanguage('ro');
  const items=Array.from({length:12},(_,i)=>({case_id:i+1,merchant:'Cafe '+i,kind:'receipt',expense_date:'2026-12-10',currency:'RON',claimed_amount:'10',category:'other',source_url:'/receipt/'+(i+1),can_view_scan:true,has_original:false}));
  request.mockResolvedValue({id:12,title:'Test',company:{name:'Acme'},items,totals:{},details:{},created_at:'2026-12-10'});
  render(<MemoryRouter initialEntries={["/expenses/12?receipt=11"]}><Routes><Route path="/expenses/:id" element={<Context.Provider value={{user:{id:9},membership:{plan:'pro'}}}><ExpenseView/></Context.Provider>}/></Routes></MemoryRouter>);
  await screen.findByLabelText('Adaugă fotografia #11');
  expect(document.activeElement.id).toBe('report-photo-11');
  expect(screen.queryByLabelText('Adaugă fotografia #10')).toBeNull();
});

it.each(['plus','business','pro'])('edits on %s outside the scan filter with no remaining allowance',async plan=>{
  setLanguage('en');
  const item={case_id:7,source_id:7,merchant:'Cafe',kind:'receipt',expense_date:'2026-10-10',currency:'RON',available_amount:'10',claimed_amount:'10',vat_amount:'0',paid_by:'employee',eligible:true,category:'other',source_url:'/receipt/7',can_view_scan:true,has_original:false};
  const saved={id:22,title:'Trip A',company:{id:5,name:'Acme'},items:[item],totals:{RON:'10'},details:{purpose:'Client',departure_date:'2026-12-01',return_date:'2026-12-05'},created_at:'2026-12-10',revision:3};
  request.mockImplementation(async url=>{
    if(url==='/expenses/companies')return [saved.company];
    if(url==='/expenses/trip-profiles')return [];
    if(url.startsWith('/expenses/sources/tree?'))return {rows:[],has_more:false};
    return {...saved};
  });
  send.mockImplementation(async (url,payload)=>{saved.title=payload.title;return {id:22}});
  render(<MemoryRouter initialEntries={['/expenses/22']}><Routes><Route path="/expenses/:id" element={<Context.Provider value={{user:{id:9},membership:{plan,usage:{expense_report:{remaining:0}}}}}><ExpenseView/></Context.Provider>}/></Routes></MemoryRouter>);
  fireEvent.click(await screen.findByText('Edit report'));
  const title=await screen.findByLabelText('Report title');
  expect(title.value).toBe('Trip A');
  fireEvent.change(title,{target:{value:'Trip B'}});
  fireEvent.change(screen.getByLabelText('Departure date'),{target:{value:'2026-12-02'}});
  fireEvent.change(screen.getByLabelText('Return date'),{target:{value:'2026-12-09'}});
  fireEvent.click(screen.getByText('2. Receipts'));
  expect(screen.getByLabelText('From date').value).toBe('2026-12-02');
  expect(screen.getByLabelText('To date').value).toBe('2026-12-09');
  expect(screen.getByLabelText('Expense date').value).toBe('2026-10-10');
  fireEvent.click(screen.getByText('3. Review'));
  const save=screen.getByText('Save changes');
  await waitFor(()=>expect(save.disabled).toBe(false));
  fireEvent.click(save);
  await screen.findByText('Trip B');
  expect(send).toHaveBeenCalledWith('/expenses/reports/22',expect.objectContaining({title:'Trip B',revision:3,items:[expect.objectContaining({source_id:7})]}),'PUT');
});
