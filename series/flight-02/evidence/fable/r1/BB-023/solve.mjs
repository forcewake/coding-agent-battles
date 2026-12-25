import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{live: boolean, parent?: string|null, fields?: Map<string, Value>, version?: number}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent: string|null,
 *     fields: [string, Value|null][], sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** Live with a chain of live parents ending at null; cycles are not visible. */
function visible(map, id) {
  let cur = id;
  let steps = 0;
  const limit = map.size + 1;
  for (;;) {
    const entry = map.get(cur);
    if (!entry || !entry.live) return false;
    if (entry.parent === null) return true;
    if (++steps > limit) return false;
    cur = entry.parent;
  }
}

function valid(map, op) {
  if (op.kind === 'create') {
    const entry = map.get(op.id);
    if (entry && entry.live) return false;
    return op.parent === null || visible(map, op.parent);
  }
  return visible(map, op.id);
}

/** The entry content an op produces on top of the given map. */
function result(map, op) {
  if (op.kind === 'create') {
    return { live: true, parent: op.parent, fields: new Map(op.fields) };
  }
  if (op.kind === 'patch') {
    const old = map.get(op.id);
    const fields = new Map(old.fields);
    for (const [key, value] of op.fields) {
      if (value === null) fields.delete(key);
      else fields.set(key, value);
    }
    return { live: true, parent: old.parent, fields };
  }
  return { live: false };
}

function run(events) {
  /** @type {Map<string, Entry>} last known server state */
  const base = new Map();
  /** @type {Map<string, Entry>} base with pending applied */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const baseVersion = (id) => {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  };

  const rebase = () => {
    view = new Map(base);
    const kept = [];
    for (const op of pending) {
      if (valid(view, op)) {
        view.set(op.id, result(view, op));
        kept.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = kept;
  };

  const accepts = (event) =>
    online && event.epoch === epoch && pending.length > 0 &&
    pending[0].op === event.op && pending[0].sent;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.parent ?? null,
          fields: Object.entries(event.fields ?? {}),
          sent: false,
        };
        if (!valid(view, op)) break;
        view.set(op.id, result(view, op));
        pending.push(op);
        break;
      }
      case 'connect':
        if (!(event.epoch > maxEpoch)) break;
        maxEpoch = event.epoch;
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
        let count = 0;
        for (const op of pending) if (op.sent) count++;
        const batch = [];
        for (const op of pending) {
          if (count >= event.max) break;
          if (op.sent) continue;
          op.sent = true;
          count++;
          batch.push(op.op);
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (!(event.version > baseVersion(event.id))) break;
        if (event.deleted) {
          base.set(event.id, { live: false, version: event.version });
        } else {
          base.set(event.id, {
            live: true,
            parent: event.parent ?? null,
            fields: new Map(Object.entries(event.fields ?? {})),
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (!accepts(event)) break;
        const op = pending.shift();
        if (event.version > baseVersion(op.id)) {
          const current = base.get(op.id);
          const applicable = op.kind === 'create'
            ? !(current && current.live)
            : Boolean(current && current.live);
          if (applicable) {
            const next = result(base, op);
            next.version = event.version;
            base.set(op.id, next);
          }
        }
        rebase();
        break;
      }
      case 'reject': {
        if (!accepts(event)) break;
        const op = pending.shift();
        dropped.push(op.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (!visible(view, id)) continue;
    records.push({
      id,
      parent: entry.parent,
      fields: Object.fromEntries(entry.fields),
      version: baseVersion(id),
    });
  }
  records.sort(byId);
  const tombstones = [];
  for (const [id, entry] of base) {
    if (!entry.live) tombstones.push({ id, version: entry.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(({ op, sent: flag }) => ({ op, sent: flag })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
