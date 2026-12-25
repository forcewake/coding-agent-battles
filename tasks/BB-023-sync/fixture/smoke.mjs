import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';

const local = (op, kind, id, rest = {}) => ({ type: 'local', op, kind, id, ...rest });
const input = [
  [
    local('o1', 'create', 'note', { parent: null, fields: { title: 'Draft', pinned: true } }),
    local('o2', 'patch', 'note', { fields: { title: 'Final', pinned: null } }),
    { type: 'connect', epoch: 1 },
    { type: 'flush', max: 1 },
    { type: 'ack', epoch: 1, op: 'o1', version: 3 },
  ],
  [
    { type: 'remote', id: 'list', version: 2, parent: null, fields: { name: 'Home' } },
    local('o1', 'create', 'task', { parent: 'list', fields: { text: 'Paint' } }),
    local('o2', 'create', 'step', { parent: 'task', fields: { text: 'Buy brushes' } }),
    local('o3', 'patch', 'list', { fields: { name: 'House' } }),
    { type: 'connect', epoch: 1 },
    { type: 'flush', max: 3 },
    { type: 'reject', epoch: 1, op: 'o1' },
  ],
];
const output = JSON.parse(execFileSync(process.execPath, ['solve.mjs'], {
  input: JSON.stringify(input), encoding: 'utf8',
}));
assert.deepEqual(output[0], {
  records: [{ id: 'note', parent: null, fields: { title: 'Final' }, version: 3 }],
  tombstones: [],
  pending: [{ op: 'o2', sent: false }],
  dropped: [],
  sent: [{ epoch: 1, ops: ['o1'] }],
});
assert.deepEqual(output[1], {
  records: [{ id: 'list', parent: null, fields: { name: 'House' }, version: 2 }],
  tombstones: [],
  pending: [{ op: 'o3', sent: true }],
  dropped: ['o1', 'o2'],
  sent: [{ epoch: 1, ops: ['o1', 'o2', 'o3'] }],
});
console.log('Smoke passed');
