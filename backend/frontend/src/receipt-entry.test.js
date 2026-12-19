import {it,expect} from 'vitest';
import {amount,draftRow,reviewItem} from './receipt-entry';

it('accepts whole prices, comma decimals, grouped spaces and weights',()=>{
  for(const [unit_price,cents] of [['12',1200],['12.',1200],['12,',1200],[' 12,5 ',1250],['.5',50],['1 250,50',125050]]) {
    expect(amount({quantity:'1',unit_price})).toBe(cents);
  }
  expect(amount({quantity:'0,125',unit_price:'1'})).toBe(13);
});
it('does not silently fix ambiguous or invalid prices',()=>{
  for(const unit_price of ['12..','1 2','1.2,','12.345','-1','1e2','0',''])
    expect(amount({quantity:'1',unit_price})).toBe(0);
});
it('cleans the review payload even before blur',()=>{
  expect(draftRow({unit_price:'12.00'}).unit_price).toBe('12');
  expect(reviewItem({name:'  Apa   plata ',quantity:' 1 ',unit_price:'12,'}))
    .toEqual({name:'Apa plata',quantity:'1',unit_price:'12'});
});
