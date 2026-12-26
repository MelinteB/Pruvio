import React from 'react';
import {it,expect,vi} from 'vitest';
import {screen,render,cleanup} from '@testing-library/react';
import ReceiptReview from './ReceiptReview';
import {longPaper} from './receiptAutoCrop.mjs';
vi.mock('./i18n',()=>({getLanguage:()=>'en'}));
vi.mock('./ReceiptPhoto',()=>({default:()=>null}));
vi.mock('./api',()=>({money:n=>String(n)}));

it('does not present a conflicting multiplication as an established amount owed',()=>{
  const draft={total:521.17,currency:'RON',items:[
    {name:'Book',quantity:1,unit_price:1837.11,total_price:19.99}
  ]};
  render(<ReceiptReview draft={draft}/>);
  expect(screen.getByText(/Prices to check/)).toBeTruthy();
  expect(screen.queryByText(/Over by/)).toBeNull();
  expect(screen.getByText('Save reviewed receipt').disabled).toBe(true);
  cleanup();
});

it('keeps the whole height and all paper edges on a patterned table',()=>{
  const w=240,h=420,data=new Uint8ClampedArray(4*w*h);
  function paint(printed){
    for(let i=0;i<w*h;i++){
      const x=i%w,y=Math.floor(i/w),left=90-Math.floor(y/30);
      const ink=printed&&y%12<2&&x%7===0;
      const paper=x>left&&x<left+70&&y>16;
      data.set(paper?(ink?[60,62,69,255]:[170,176,185,255]):[180,104,72,255],4*i);
    }
    return longPaper(data,w,h);
  }
  const box=paint(true);
  expect(box.x*w).toBeLessThan(77);
  expect((box.x+box.w)*w).toBeGreaterThan(160);
  expect([box.y,box.h]).toEqual([0,1]);
  expect(paint(false)).toBeNull();
});
