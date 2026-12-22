import {it, expect} from 'vitest';
import {scanPercent} from './ScanProgress';

it('keeps scan estimates monotone and below completion until a response',()=>{
  for (const saving of [true,false]) {
    expect(scanPercent(0,0,saving)).toBe(0);
    expect(scanPercent(50,0,saving)).toBe(10);
    expect(scanPercent(100,0,saving)).toBe(20);
    const series=[0,1,5,20,60,120,600].map(s=>scanPercent(100,s,saving));
    expect(series).toEqual([...series].sort((a,b)=>a-b));
    expect(Math.max(...series)).toBe(95);
    expect(scanPercent(101,0,saving)).toBe(98);
  }
});
