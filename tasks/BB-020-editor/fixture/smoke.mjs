import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';

const sessions = [
  { base: 'cat', events: [
    { type: 'local', id: 'a', at: 2, remove: 1, text: 'r' },
    { type: 'local', id: 'b', at: 3, remove: 0, text: 's' },
    { type: 'undo' },
    { type: 'ack', rev: 1, id: 'a' },
    { type: 'redo' },
  ] },
  { base: 'abc', events: [
    { type: 'local', id: 'p', at: 1, remove: 1, text: 'B' },
    { type: 'remote', rev: 1, at: 0, remove: 0, text: '🌍' },
  ] },
];
const results = JSON.parse(execFileSync(process.execPath, ['solve.mjs'], {
  input: JSON.stringify(sessions), encoding: 'utf8',
}));
assert.deepEqual(results, [
  { rev: 1, confirmed: 'car', text: 'cars', pending: [{ id: 'b', splices: [[3, 0, 's']] }] },
  { rev: 1, confirmed: '🌍abc', text: '🌍aBc', pending: [{ id: 'p', splices: [[3, 1, 'B']] }] },
]);
console.log('Smoke passed');
