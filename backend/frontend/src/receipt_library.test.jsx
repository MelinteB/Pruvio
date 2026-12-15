import React from 'react';
import {it,expect,afterEach} from 'vitest';
import {render,cleanup,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {ReceiptRow,receiptInfo} from './ReceiptLibrary';
import {ReceiptPaper} from './ReceiptPaper';

afterEach(cleanup);
const bill={token:'shared',bill_total:123,my_total:42,currency:'EUR',status:'open',remaining_total:20};
const row={id:1,merchantName:'Cafe',bills:[bill]};
function show(entry){
  render(<MemoryRouter><ReceiptRow entry={entry} formatDate={()=>'Dec'}/></MemoryRouter>);
  return screen.getByRole('link');
}
it('keeps a shared scan in the owner library and uses its receipt total',()=>{
  const link=show({...row,receipt:{receipt_total:115,currency:'EUR'}});
  expect(link.getAttribute('href')).toBe('/receipt/1');
  expect(link.textContent).toContain('115.00 EUR');
  expect(link.textContent).toContain('My scan');
});
it('respects source ownership even when a split filter omits the receipt',()=>{
  expect(receiptInfo({...row,bills:[{...bill,source_owned:true}]}).mine).toBe(true);
});
it('opens the authorized shared bill and distinguishes its total from my contribution',()=>{
  const link=show(row);
  expect(link.getAttribute('href')).toBe('/bill/shared');
  expect(link.textContent).toContain('123.00 EUR');
  expect(link.textContent).not.toContain('42.00');
});
it('shows only matching assignments on the items tab',()=>{
  render(<ReceiptPaper receipt={{items:[{id:2,name:'Cake',quantity:1}]}}
    split={{items:[{item_id:2,assignments:[{assigned_to:'Ana'}]}]}}/>);
  expect(screen.getByText('Ana')).toBeTruthy();
});
