import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';

const find = query => ({ type: 'search', scope: 'docs', query });
const done = (request, items) => ({ type: 'success', request, items, more: false });
const draft = { id: '1', label: 'Draft' };
const diagram = { id: '2', label: 'Diagram' };
const input = [
  [find('d'), done(1, [draft, diagram]), { type: 'move', by: 1 }],
  [find('d'), find('di'), done(1, [draft]), done(2, [diagram])],
];
const output = JSON.parse(execFileSync(process.execPath, ['search.mjs'], {
  input: JSON.stringify(input), encoding: 'utf8',
}));
assert.equal(output[0].selected, '2');
assert.deepEqual(output[1].items, [diagram]);
console.log('Smoke passed');
