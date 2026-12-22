import {test, expect} from 'vitest';
import {bulkSelection,expenseCsv,saveExpense} from './expenseTools';
import {reviewExpenses} from './expenseReview';

const receipt={case_id:1,source_id:1,kind:'receipt',eligible:true,available_amount:'10.00',currency:'RON'};
const bill={...receipt,source_id:4,kind:'bill',source_url:'/bill/secret'};
const groups=[{case_id:1,receipt,bills:[bill]}];
const item={...bill,paid_by:'employee',claimed_amount:'3.50',vat_amount:'0.60',expense_date:'2026-12-10'};
const entry=s=>({...s,claimed_amount:s.available_amount});

test('bulk replacement preserves edits and skips unavailable shares',()=>{
  const existing={'bill:4':item};
  expect(bulkSelection(existing,groups,'bill',entry)).toEqual(existing);
  expect(bulkSelection(existing,groups,'receipt',entry)).toEqual({'receipt:1':entry(receipt)});
  expect(bulkSelection({},[{...groups[0],bills:[{...bill,eligible:false}]}],'bill',entry)).toEqual({});
});
test('bulk selection caps at 1000 unique receipts',()=>{
  const many=Array.from({length:1050},(_,i)=>({case_id:i,receipt:{...receipt,case_id:i,source_id:i},bills:[]}));
  expect(Object.keys(bulkSelection({},many,'receipt',entry)).length).toBe(1000);
});
test('CSV keeps attribution without exporting split tokens or spreadsheet formulas',()=>{
  const csv=expenseCsv({items:[{...item,merchant:'  =bad',notes:'"A", B'}],title:'Test',
    company:{name:'Company'},details:{cost_center:'Ops'},employee:'Alex',id:123}, {},v=>v);
  expect(csv.includes('/bill/secret')).toBe(false);
  expect(csv.includes("'  =bad")).toBe(true);
  expect(csv.includes('""A"", B')).toBe(true);
  expect(csv.includes('Personal split share #4')).toBe(true);
  expect(csv.includes('Ops')).toBe(true);
});
test('VAT, cap and advance validation identify invalid claims',()=>{
  expect(reviewExpenses([{...item,vat_amount:'3.51'}],groups,{}).key).toBe('bill:4');
  expect(reviewExpenses([{...item,claimed_amount:'10.01'}],groups,{}).key).toBe('bill:4');
  expect(!!reviewExpenses([item],groups,{advance_amount:'1',advance_currency:'EUR'}).error).toBe(true);
  expect(reviewExpenses([item],groups,{advance_amount:'5',advance_currency:'RON'}).rows)
    .toEqual([{currency:'RON',total:350,employee:350,vat:60,advance:500}]);
});

test('Android picker cancellation writes no bytes',async()=>{
  expect(await saveExpense(new Blob(['x']),'test.csv',{openReport:async()=>({})})).toBe(false);
});
test('Android exports bytes in order and closes the destination',async()=>{
  const text='a'.repeat(220000)+'text';
  let output='',closed=false;
  const saver={openReport:async()=>({token:'abc'}),writeReport:async({data})=>{output+=atob(data)},
    closeReport:async({token})=>{closed=token==='abc'}};
  expect(await saveExpense(new Blob([text]),'test.pdf',saver)).toBe(true);
  expect(output===text&&closed).toBe(true);
});
