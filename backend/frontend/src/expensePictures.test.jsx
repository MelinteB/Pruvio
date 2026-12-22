import React from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import {setLanguage} from './i18n';
import {ExpenseView} from './Expenses';
import {request} from './api';

vi.mock('./api',()=>({headers:()=>({'X-Pruvs-User':'9'}),request:vi.fn(),money:(a,c)=>a+' '+c}));
vi.mock('./localReceipts',()=>({getLocalReceipt:async()=>null}));
afterEach(()=>{cleanup();vi.unstubAllGlobals();setLanguage('en');vi.restoreAllMocks()});
it('shows only owned images and requests both PDFs in the selected language',async()=>{
  setLanguage('ro');
  const item={case_id:7,merchant:'Demo',kind:'receipt',expense_date:'2026-12-10',currency:'RON',claimed_amount:'10',category:'other',source_url:'/receipt/7',can_view_scan:true};
  request.mockResolvedValue({id:11,title:'Test',company:{name:'Acme'},items:[item,{...item,case_id:99,kind:'bill',can_view_scan:false}],totals:{},details:{},created_at:'2026-12-10'});
  const fetcher=vi.fn(async path=>({ok:true,blob:async()=>new Blob(['sample'],{type:path.includes('/pdf')?'application/pdf':'image/png'})}));
  vi.stubGlobal('fetch',fetcher);
  vi.stubGlobal('pruvsReceiptSaver',{openReport:async()=>({})});
  const OldURL=globalThis.URL;
  vi.stubGlobal('URL',class extends OldURL{static createObjectURL(){return 'blob:test'} static revokeObjectURL(){}});
  render(<MemoryRouter><Context.Provider value={{user:{id:9}}}><ExpenseView/></Context.Provider></MemoryRouter>);
  expect((await screen.findByAltText('Imagine bon 1')).getAttribute('src')).toBe('blob:test');
  expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/v1/receipts/7/original']);
  fireEvent.click(screen.getByText('Descarcă PDF cu documente'));
  await waitFor(()=>expect(screen.getByText('Descarcă rezumatul PDF').disabled).toBe(false));
  fireEvent.click(screen.getByText('Descarcă rezumatul PDF'));
  await waitFor(()=>expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/v1/receipts/7/original',
    '/api/v1/expenses/reports/11/pdf?lang=ro&scans=true','/api/v1/expenses/reports/11/pdf?lang=ro&scans=false']));
});
