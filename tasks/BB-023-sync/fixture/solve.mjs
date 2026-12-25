import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Record<string, Value>, version: number}} Row
 * @typedef {{op: string, id: string, sent: boolean}} Queued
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

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Row>} */
  const rows = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const row = rows.get(event.id);
        if (event.kind === 'create') {
          if (row) break;
          rows.set(event.id, { parent: event.parent, fields: event.fields, version: 0 });
        } else if (!row) {
          break;
        } else if (event.kind === 'patch') {
          Object.assign(row.fields, event.fields);
        } else {
          rows.delete(event.id);
        }
        pending.push({ op: event.op, id: event.id, sent: false });
        break;
      }
      case 'connect':
        online = true;
        epoch = event.epoch;
        break;
      case 'disconnect':
        online = false;
        break;
      case 'flush': {
        if (!online) break;
        const batch = pending.filter(op => !op.sent).slice(0, event.max);
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'ack': {
        const done = pending.find(op => op.op === event.op);
        if (!done) break;
        pending = pending.filter(op => op !== done);
        const row = rows.get(done.id);
        if (row) row.version = event.version;
        break;
      }
      case 'reject':
        if (!pending.some(op => op.op === event.op)) break;
        pending = pending.filter(op => op.op !== event.op);
        dropped.push(event.op);
        break;
      case 'remote':
        if (event.deleted) rows.delete(event.id);
        else rows.set(event.id, { parent: event.parent, fields: event.fields, version: event.version });
        break;
    }
  }

  return {
    records: [...rows].map(([id, row]) => ({ id, ...row })).sort(byId),
    tombstones: [],
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
