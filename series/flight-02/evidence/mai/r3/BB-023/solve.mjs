import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Record<string, Value>, version: number}|{deleted: true, version: number}} Row
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string,
 *   parent?: string|null, fields?: Record<string, Value|null>, sent: boolean}} Queued
 * @typedef {{type: 'local', op: string, kind: 'create'|'patch'|'delete', id: string,
 *     parent?: string|null, fields?: Record<string, Value|null>}
 *   | {type: 'connect', epoch: number}
 *   | {type: 'disconnect'}
 *   | {type: 'flush', max: number}
 *   | {type: 'remote', id: string, version: number, parent?: string|null,
 *     fields?: Record<string, Value>, deleted?: true}
 *   | {type: 'ack', epoch: number, op: string, version: number}
 *   | {type: 'reject', epoch: number, op: string}} SyncEvent
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const cloneRow = row => row.deleted
  ? { deleted: true, version: row.version }
  : { parent: row.parent, fields: { ...row.fields }, version: row.version };

/** @param {Map<string, Row>} rows @param {string} id */
function isVisible(rows, id) {
  const visiting = new Set();
  while (true) {
    if (visiting.has(id)) return false;
    visiting.add(id);
    const row = rows.get(id);
    if (!row || row.deleted) return false;
    if (row.parent === null) return true;
    id = row.parent;
  }
}

/**
 * @param {Map<string, Row>} rows
 * @param {Pick<Queued, 'kind'|'id'|'parent'|'fields'>} op
 */
function valid(rows, op) {
  if (op.kind === 'create') {
    const row = rows.get(op.id);
    return (!row || row.deleted) && (op.parent === null || isVisible(rows, op.parent));
  }
  return isVisible(rows, op.id);
}

/**
 * @param {Map<string, Row>} rows
 * @param {Pick<Queued, 'kind'|'id'|'parent'|'fields'>} op
 */
function apply(rows, op, version) {
  if (op.kind === 'create') {
    rows.set(op.id, { parent: op.parent, fields: { ...op.fields }, version });
    return;
  }
  if (op.kind === 'delete') {
    rows.set(op.id, { deleted: true, version });
    return;
  }
  const row = rows.get(op.id);
  const fields = { ...row.fields };
  for (const [key, value] of Object.entries(op.fields)) {
    if (value === null) delete fields[key];
    else fields[key] = value;
  }
  rows.set(op.id, { parent: row.parent, fields, version });
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Row>} */
  const base = new Map();
  /** @type {Queued[]} */
  let pending = [];
  /** @type {Map<string, Row>} */
  let view = new Map();
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  function rebase() {
    view = new Map([...base].map(([id, row]) => [id, cloneRow(row)]));
    const survivors = [];
    for (const op of pending) {
      if (!valid(view, op)) {
        dropped.push(op.op);
        continue;
      }
      const version = base.get(op.id)?.version ?? 0;
      apply(view, op, version);
      survivors.push(op);
    }
    pending = survivors;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        if (!valid(view, event)) break;
        const queued = { ...event, type: undefined, sent: false };
        delete queued.type;
        pending.push(queued);
        apply(view, queued, base.get(event.id)?.version ?? 0);
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        for (const op of pending) op.sent = false;
        break;
      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        const batch = pending.filter(op => !op.sent).slice(0, event.max);
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'ack': {
        const done = pending[0];
        if (!done || !done.sent || event.epoch !== epoch || event.op !== done.op) break;
        pending.shift();
        const oldVersion = base.get(done.id)?.version ?? 0;
        if (event.version > oldVersion) apply(base, done, event.version);
        rebase();
        break;
      }
      case 'reject': {
        const done = pending[0];
        if (!done || !done.sent || event.epoch !== epoch || event.op !== done.op) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      }
      case 'remote': {
        const oldVersion = base.get(event.id)?.version ?? 0;
        if (event.version <= oldVersion) break;
        base.set(event.id, event.deleted
          ? { deleted: true, version: event.version }
          : { parent: event.parent, fields: { ...event.fields }, version: event.version });
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, row] of view) {
    if (!row.deleted && isVisible(view, id)) {
      records.push({ id, parent: row.parent, fields: row.fields, version: base.get(id)?.version ?? 0 });
    }
  }
  const tombstones = [...base]
    .filter(([, row]) => row.deleted)
    .map(([id, row]) => ({ id, version: row.version }))
    .sort(byId);

  return {
    records: records.sort(byId),
    tombstones,
    pending: pending.map(({ op, sent: opSent }) => ({ op, sent: opSent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
