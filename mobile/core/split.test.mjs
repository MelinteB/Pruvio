import test from 'node:test';
import assert from 'node:assert/strict';
import {splitAmount} from './split.mjs';
test('every ban is assigned exactly once', () => {
  for (const total of [1, 21, 100, 1000, 1999, 9999999999]) {
    for (let count = 1; count <= 99; count++) {
      const groups = splitAmount((total / 100).toFixed(2), String(count));
      assert.equal(groups.reduce((sum,g) => sum + g.cents * g.people, 0), total);
      assert.equal(groups.reduce((sum,g) => sum + g.people, 0), count);
    }
  }
});
test('Romanian decimal separator and invalid inputs', () => {
  assert.deepEqual(splitAmount('19,9','2'), [{people:2,cents:995}]);
  for (const total of ['0','5.555','1e2','-1','']) assert.equal(splitAmount(total,'3'),null);
  for (const count of ['0','100','-3','1.5','']) assert.equal(splitAmount('10',count),null);
});
