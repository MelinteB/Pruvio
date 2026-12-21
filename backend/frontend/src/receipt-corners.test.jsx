import React from 'react';
import {it,expect} from 'vitest';
import {render} from '@testing-library/react';
import {CornerGuide} from './ReceiptCamera';

it('keeps all four corners fixed while readiness changes',()=>{
  const {container,rerender,unmount}=render(<CornerGuide ratio={.5625} ready={false}/>);
  const paths=()=>Array.from(container.querySelectorAll('path'),p=>p.getAttribute('d'));
  const corners=paths();
  expect(corners).toHaveLength(4);
  rerender(<CornerGuide ratio={.5625} ready={true}/>);
  expect(paths()).toEqual(corners);
  expect(container.querySelector('svg').getAttribute('data-ready')).toBe('true');
  unmount();
});
