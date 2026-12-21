import React from 'react';
import {it,expect} from 'vitest';
import {render} from '@testing-library/react';
import {CornerGuide,canCapture} from './ReceiptCamera';

it('shows four corners only when the shutter can fire',()=>{
  const guide=(hint,saving=false)=><CornerGuide ratio={.5625} ready={canCapture({hint,ratio:.5625},saving)}/>;
  const {container,rerender,unmount}=render(guide('loading'));
  const corners=()=>container.querySelectorAll('path').length;
  expect(corners()).toBe(0);
  for(const hint of ['steady','angle','find','dark','glare','prices','blur','closer','back','contrast','error','unavailable']){
    rerender(guide('ready'));
    expect(corners()).toBe(4);
    rerender(guide(hint));
    expect(corners()).toBe(0);
  }
  rerender(guide('ready',true));
  expect(corners()).toBe(0);
  expect(canCapture({hint:'ready'},false)).toBe(false);
  unmount();
});
