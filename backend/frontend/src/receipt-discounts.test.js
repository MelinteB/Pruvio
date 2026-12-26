import {test, expect} from 'vitest';
import {amount,draftRow,reviewItem} from './receipt-entry';

test('preserve scanned product prices without reconstructing the gross amount',()=>{
  const milk=draftRow({name:'Milk',quantity:3,unit_price:4.67,total_price:14,line_adjustment_total:-1});
  expect(reviewItem(milk)).toEqual({name:'Milk',quantity:'3',unit_price:'4.67'});
});

test('one receipt discount, entered as a positive amount',()=>{
  const voucher=draftRow({name:'Voucher',quantity:1,total_price:-2.50});
  expect(amount(voucher)).toBe(-250);
  expect(reviewItem({...voucher,unit_price:'2,50'})).toEqual({
    name:'Voucher',kind:'discount',unit_price:'2.50',quantity:'1'
  });
  expect(amount({...voucher,unit_price:'-2.50'})).toBe(0);
});
