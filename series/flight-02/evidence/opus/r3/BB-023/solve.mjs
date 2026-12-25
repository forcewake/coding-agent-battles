import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{live: boolean, parent: string|null, fields: Record<string, Value>|null}} State
 * @typedef {State & {version: number}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent?: string|null,
 *     fields?: Record<string, Value|null>, sent: boolean}} Queued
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

// Entries are immutable, so base and view can share them. Field maps have no
// prototype, which keeps keys such as "__proto__" ordinary.
const copyFields = fields => Object.assign(Object.create(null), fields);

/** @param {Map<string, State>} rows */
function isVisible(rows, id) {
  // A walk longer than the number of rows must be going around a cycle.
  for (let steps = rows.size; steps >= 0; steps--) {
    const row = rows.get(id);
    if (!row?.live) return false;
    if (row.parent === null) return true;
    id = row.parent;
  }
  return false;
}

/** @param {Map<string, State>} rows @param {Queued} op */
function isValid(rows, op) {
  if (op.kind !== 'create') return isVisible(rows, op.id);
  return !rows.get(op.id)?.live && (op.parent === null || isVisible(rows, op.parent));
}

/** @param {State|undefined} row @param {Queued} op @returns {State} */
function applyOp(row, op) {
  if (op.kind === 'delete') return { live: false, parent: null, fields: null };
  if (op.kind === 'create') {
    return { live: true, parent: op.parent, fields: copyFields(op.fields) };
  }
  const fields = copyFields(row.fields);
  for (const [key, value] of Object.entries(op.fields)) {
    if (value === null) delete fields[key];
    else fields[key] = value;
  }
  return { live: true, parent: row.parent, fields };
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Entry>} */
  const base = new Map();
  /** @type {Map<string, State>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;
  const unsendAll = () => {
    for (const op of pending) op.sent = false;
  };
  const rebase = () => {
    view = new Map(base);
    pending = pending.filter(op => {
      if (!isValid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      view.set(op.id, applyOp(view.get(op.id), op));
      return true;
    });
  };
  const isCurrentReply = event =>
    online && event.epoch === epoch && pending.length > 0
    && pending[0].sent && pending[0].op === event.op;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const { op, kind, id, parent, fields } = event;
        const queued = { op, kind, id, parent, fields, sent: false };
        if (!isValid(view, queued)) break;
        view.set(id, applyOp(view.get(id), queued));
        pending.push(queued);
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
        online = true;
        epoch = event.epoch;
        unsendAll();
        break;
      case 'disconnect':
        online = false;
        unsendAll();
        break;
      case 'flush': {
        if (!online) break;
        const room = event.max - pending.filter(op => op.sent).length;
        if (room <= 0) break;
        const batch = pending.filter(op => !op.sent).slice(0, room);
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'ack': {
        if (!isCurrentReply(event)) break;
        const done = pending.shift();
        if (event.version > versionOf(done.id)) {
          base.set(done.id, { ...applyOp(base.get(done.id), done), version: event.version });
        }
        rebase();
        break;
      }
      case 'reject':
        if (!isCurrentReply(event)) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      case 'remote':
        if (event.version <= versionOf(event.id)) break;
        base.set(event.id, event.deleted
          ? { live: false, parent: null, fields: null, version: event.version }
          : { live: true, parent: event.parent, fields: copyFields(event.fields),
              version: event.version });
        rebase();
        break;
    }
  }

  return {
    records: [...view.keys()].filter(id => isVisible(view, id)).map(id => {
      const { parent, fields } = view.get(id);
      return { id, parent, fields, version: versionOf(id) };
    }).sort(byId),
    tombstones: [...base].filter(([, entry]) => !entry.live)
      .map(([id, { version }]) => ({ id, version })).sort(byId),
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
