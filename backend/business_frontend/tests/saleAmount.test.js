import test from 'node:test';
import assert from 'node:assert/strict';
import {readMinor} from '../src/saleAmount.js';

test('completed-sale amounts keep exact cents and enforce the API bounds',()=>{
  for(const [input,expected] of [['0.01',1],['19.9',1990],['19.99',1999],['100000.00',10000000]])
    assert.equal(readMinor(input),expected);
  for(const bad of ['','0','-1','1.999','1e3','1.','100000.01','NaN'])
    assert.equal(readMinor(bad),null);
});
