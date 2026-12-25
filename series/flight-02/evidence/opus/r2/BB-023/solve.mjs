import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Map<string, Value>}} Row a live record
 * @typedef {{version: number, row: Row|null}} Entry a base entry, a tombstone if row is null
 * @typedef {{type: 'local', op: string, kind: 'create'|'patch'|'delete', id: string,
 *     parent?: string|null, fields?: Record<string, Value|null>}} LocalOp
 * @typedef {{edit: LocalOp, sent: boolean}} Queued
 * @typedef {LocalOp
 *   | {type: 'connect', epoch: number}
 *   | {type: 'disconnect'}
 *   | {type: 'flush', max: number}
 *   | {type: 'remote', id: string, version: number, parent?: string|null,
 *     fields?: Record<string, Value>, deleted?: true}
 *   | {type: 'ack', epoch: number, op: string, version: number}
 *   | {type: 'reject', epoch: number, op: string}} SyncEvent
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** Whether every record from id up to a root is live, without a cycle. */
function isVisible(rows, id) {
  const seen = new Set();
  while (id !== null) {
    const row = rows.get(id);
    if (!row || seen.has(id)) return false;
    seen.add(id);
    id = row.parent;
  }
  return true;
}

function isValid(rows, edit) {
  if (edit.kind !== 'create') return isVisible(rows, edit.id);
  return !rows.has(edit.id) && isVisible(rows, edit.parent);
}

/** The live row an edit leaves behind, or null for a tombstone. Never alters `row`. */
function edited(row, edit) {
  if (edit.kind === 'delete') return null;
  if (edit.kind === 'create') {
    return { parent: edit.parent, fields: new Map(Object.entries(edit.fields)) };
  }
  const fields = new Map(row.fields);
  for (const [key, value] of Object.entries(edit.fields)) {
    if (value === null) fields.delete(key);
    else fields.set(key, value);
  }
  return { parent: row.parent, fields };
}

function applyTo(rows, edit) {
  const row = edited(rows.get(edit.id), edit);
  if (row) rows.set(edit.id, row);
  else rows.delete(edit.id);
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Entry>} */
  const base = new Map();
  /** @type {Map<string, Row>} live rows of the view */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;

  const unsendAll = () => {
    for (const item of pending) item.sent = false;
  };

  const rebase = () => {
    view = new Map();
    for (const [id, { row }] of base) if (row) view.set(id, row);
    pending = pending.filter(({ edit }) => {
      if (isValid(view, edit)) {
        applyTo(view, edit);
        return true;
      }
      dropped.push(edit.op);
      return false;
    });
  };

  /** Dequeue the op a reply answers, or return undefined for a stale reply. */
  const settle = reply => {
    const first = pending[0];
    if (!online || reply.epoch !== epoch || !first?.sent || first.edit.op !== reply.op) {
      return undefined;
    }
    return pending.shift().edit;
  };

  for (const event of events) {
    switch (event.type) {
      case 'local':
        if (!isValid(view, event)) break;
        applyTo(view, event);
        pending.push({ edit: event, sent: false });
        break;
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        unsendAll();
        break;
      case 'disconnect':
        online = false;
        unsendAll();
        break;
      case 'flush': {
        if (!online) break;
        const room = event.max - pending.filter(item => item.sent).length;
        if (room <= 0) break;
        const batch = pending.filter(item => !item.sent).slice(0, room);
        for (const item of batch) item.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(item => item.edit.op) });
        break;
      }
      case 'remote':
        if (event.version <= versionOf(event.id)) break;
        base.set(event.id, {
          version: event.version,
          row: event.deleted
            ? null
            : { parent: event.parent, fields: new Map(Object.entries(event.fields)) },
        });
        rebase();
        break;
      case 'ack': {
        const edit = settle(event);
        if (!edit) break;
        if (event.version > versionOf(edit.id)) {
          const row = edited(base.get(edit.id)?.row, edit);
          base.set(edit.id, { version: event.version, row });
        }
        rebase();
        break;
      }
      case 'reject': {
        const edit = settle(event);
        if (!edit) break;
        dropped.push(edit.op);
        rebase();
        break;
      }
    }
  }

  return {
    records: [...view]
      .filter(([id]) => isVisible(view, id))
      .map(([id, { parent, fields }]) => ({
        id, parent, fields: Object.fromEntries(fields), version: versionOf(id),
      }))
      .sort(byId),
    tombstones: [...base]
      .filter(([, { row }]) => !row)
      .map(([id, { version }]) => ({ id, version }))
      .sort(byId),
    pending: pending.map(({ edit, sent }) => ({ op: edit.op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
