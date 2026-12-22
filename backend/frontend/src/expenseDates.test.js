import {test, expect} from 'vitest';
import {billPeriod,previewAmounts} from './expenseDates';

test('trip defaults, custom dates and cleared dates are independent of expense edits',()=>{
  const details={departure_date:'2026-12-02',return_date:'2026-12-09'};
  expect(billPeriod(details)).toEqual(['2026-12-02','2026-12-09']);
  expect(billPeriod(details,['',''])).toEqual(['','']);
  expect(billPeriod(details,['2026-12-01','2026-12-12'])).toEqual(['2026-12-01','2026-12-12']);
  expect(billPeriod(details,null)[0]).toBe('2026-12-02');
});

test('preview follows edited expense dates for full and split receipts',()=>{
  const sources=new Map(['receipt:1','bill:2'].map(key=>[key,{currency:'EUR',date:'2026-12-15'}]));
  const items={'receipt:1':{expense_date:'2026-12-02',claimed_amount:'2'},
    'bill:2':{expense_date:'2026-12-04',claimed_amount:'3'}};
  expect(previewAmounts(items,sources).map(i=>i.expense_date)).toEqual(['2026-12-02','2026-12-04']);
  items['bill:2'].expense_date='2026-12-03';
  expect(previewAmounts(items,sources)[1].expense_date).toBe('2026-12-03');
});
