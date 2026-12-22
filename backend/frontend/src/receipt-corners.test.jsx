import React from 'react';
import {it,expect} from 'vitest';
import {render} from '@testing-library/react';
import {CornerGuide,canCapture} from './ReceiptCamera';
import {receiptFrame} from './receiptFrame.mjs';

it('keeps capture available while quality guidance changes',()=>{
  const ratio=.5625;
  const {container,rerender,unmount}=render(<CornerGuide/>);
  expect(container.querySelector('svg')).toBeNull();
  for(const hint of ['steady','angle','find','dark','glare','prices','blur','closer','back','contrast','manual','error','ready']){
    expect(canCapture({hint,ratio},false)).toBe(true);
    expect(canCapture({hint,ratio},true)).toBe(false);
    rerender(<CornerGuide ratio={ratio} ready={hint==='ready'}/>);
    expect(container.querySelectorAll('path').length).toBe(4);
    expect(container.querySelector('svg').dataset.ready).toBe(String(hint==='ready'));
  }
  for(const hint of ['loading','unavailable','ready']) expect(canCapture({hint},false)).toBe(false);
  unmount();
});

it('recognizes pale paper on a light table without treating a blank frame as paper',()=>{
  const image={width:100,height:160,data:new Uint8Array(100*160*4).fill(210)};
  expect(receiptFrame(image).hint).toBe('contrast');
  for(let y=10;y<150;y++)image.data.fill(230,(100*y+20)*4,(100*y+80)*4);
  const first=receiptFrame(image);
  expect(receiptFrame(image,first.corners).hint).toBe('ready');
});
