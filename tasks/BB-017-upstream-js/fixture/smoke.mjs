import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';

const page = (...texts) => texts.map(text => ({ type: 'heading', text, preserveCase: false }));
const input = [
  page('Set up', 'Usage', 'Set up'),
  page('Foo', 'Foo', 'Foo 2'),
];
const output = JSON.parse(execFileSync(process.execPath, ['solve.mjs'], {
  input: JSON.stringify(input), encoding: 'utf8',
}));
assert.deepEqual(output[0], ['set-up', 'usage', 'set-up-2']);
assert.deepEqual(output[1], ['foo', 'foo-2', 'foo-2-2']);
console.log('Smoke passed');
