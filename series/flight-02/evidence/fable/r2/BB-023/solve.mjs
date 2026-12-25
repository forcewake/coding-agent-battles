import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent?: string|null, fields?: Map<string, Value>}} Entry
 * @typedef {{parent: string|null, fields: Map<string, Value>}} Row
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent: string|null,
 *     fields: [string, Value|null][], sent: boolean}} Queued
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

/**
 * A record is visible when it is live and its parent chain ends at a root
 * without passing through a missing record or a cycle.
 * @param {Map<string, Row>} rows
 * @param {string} id
 */
function visible(rows, id) {
  const seen = new Set();
  let at = id;
  for (;;) {
    const row = rows.get(at);
    if (!row || seen.has(at)) return false;
    if (row.parent === null) return true;
    seen.add(at);
    at = row.parent;
  }
}

/** @param {Map<string, Row>} rows @param {Queued} op */
function valid(rows, op) {
  if (op.kind === 'create') {
    return !rows.has(op.id) && (op.parent === null || visible(rows, op.parent));
  }
  return visible(rows, op.id);
}

/** @param {Map<string, Value>} fields @param {[string, Value|null][]} changes */
function patch(fields, changes) {
  for (const [key, value] of changes) {
    if (value === null) fields.delete(key);
    else fields.set(key, value);
  }
}

/** @param {Map<string, Row>} rows @param {Queued} op */
function apply(rows, op) {
  if (op.kind === 'create') {
    const fields = new Map();
    patch(fields, op.fields);
    rows.set(op.id, { parent: op.parent, fields });
  } else if (op.kind === 'patch') {
    patch(rows.get(op.id).fields, op.fields);
  } else {
    rows.delete(op.id);
  }
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** Last known server state, tombstones included. @type {Map<string, Entry>} */
  const base = new Map();
  /** Live records of base with every pending op applied. @type {Map<string, Row>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;

  const rebase = () => {
    view = new Map();
    for (const [id, entry] of base) {
      if (entry.live) view.set(id, { parent: entry.parent, fields: new Map(entry.fields) });
    }
    const kept = [];
    for (const op of pending) {
      if (valid(view, op)) {
        apply(view, op);
        kept.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = kept;
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        /** @type {Queued} */
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.kind === 'create' ? event.parent ?? null : null,
          fields: event.kind === 'delete' ? [] : Object.entries(event.fields ?? {}),
          sent: false,
        };
        if (!valid(view, op)) break;
        apply(view, op);
        pending.push(op);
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
        let count = pending.reduce((n, op) => n + (op.sent ? 1 : 0), 0);
        const batch = [];
        for (const op of pending) {
          if (count >= event.max) break;
          if (op.sent) continue;
          op.sent = true;
          count += 1;
          batch.push(op.op);
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (!(event.version > versionOf(event.id))) break;
        if (event.deleted) {
          base.set(event.id, { version: event.version, live: false });
        } else {
          base.set(event.id, {
            version: event.version,
            live: true,
            parent: event.parent ?? null,
            fields: new Map(Object.entries(event.fields ?? {})),
          });
        }
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const first = pending[0];
        if (!first || !first.sent || first.op !== event.op || event.epoch !== epoch) break;
        pending.shift();
        if (event.type === 'reject') {
          dropped.push(first.op);
        } else if (event.version > versionOf(first.id)) {
          const entry = base.get(first.id);
          if (first.kind === 'create') {
            const fields = new Map();
            patch(fields, first.fields);
            base.set(first.id, { version: event.version, live: true, parent: first.parent, fields });
          } else if (first.kind === 'delete') {
            base.set(first.id, { version: event.version, live: false });
          } else if (entry && entry.live) {
            patch(entry.fields, first.fields);
            entry.version = event.version;
          }
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, row] of view) {
    if (!visible(view, id)) continue;
    records.push({
      id,
      parent: row.parent,
      fields: Object.fromEntries(row.fields),
      version: versionOf(id),
    });
  }
  const tombstones = [];
  for (const [id, entry] of base) {
    if (!entry.live) tombstones.push({ id, version: entry.version });
  }
  return {
    records: records.sort(byId),
    tombstones: tombstones.sort(byId),
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
