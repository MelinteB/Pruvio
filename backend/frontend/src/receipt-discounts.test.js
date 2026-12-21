import {expect, test} from 'vitest';
import {amount, draftRow, reviewItem} from './receipt-entry';

test('a scanned line reduction is applied once, even with a rounded net unit price',()=>{
  const milk=draftRow({name:'Milk',quantity:3,unit_price:4.67,total_price:14,line_adjustment_total:-1});
  expect(amount(milk)).toBe(1400);
  expect(reviewItem(milk)).toEqual({name:'Milk',quantity:'3',unit_price:'5.00',discount:'1.00'});
  expect(amount({...milk,discount:null})).toBe(1500);
});

test('voucher amounts are entered as positive values and subtracted once',()=>{
  const row=draftRow({name:'Voucher',total_price:-2.50});
  expect(amount(row)).toBe(-250);
  expect(reviewItem({...row,unit_price:'2,50'})).toEqual({
    name:'Voucher',kind:'discount',unit_price:'2.50',quantity:'1'
  });
  expect(amount({...row,unit_price:'-2.50'})).toBe(0);
});

test('only valid partial reductions count towards a product',()=>{
  const row=draftRow({name:'Product',quantity:'0,5',unit_price:10});
  expect(amount({...row,discount:'0,25'})).toBe(475);
  for(const discount of ['','0','-1','1.005','5','6'])
    expect(amount({...row,discount})).toBe(0);
});
