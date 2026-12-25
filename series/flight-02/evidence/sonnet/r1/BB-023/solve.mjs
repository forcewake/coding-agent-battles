import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent: string|null, fields: Map<string, Value>}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent?: string|null,
 *     fields?: Record<string, Value|null>, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** Live, with every ancestor live and no parent cycle. */
function visible(state, id) {
  let current = id;
  for (let hops = 0; hops <= state.size; hops++) {
    const entry = state.get(current);
    if (!entry || !entry.live) return false;
    if (entry.parent === null) return true;
    current = entry.parent;
  }
  return false;
}

function valid(state, op) {
  if (op.kind !== 'create') return visible(state, op.id);
  return !state.get(op.id)?.live && (op.parent === null || visible(state, op.parent));
}

/** Apply an op's effect, replacing the entry so that base is never mutated. */
function apply(state, op) {
  const old = state.get(op.id);
  const version = old?.version ?? 0;
  if (op.kind === 'create') {
    state.set(op.id, { version, live: true, parent: op.parent, fields: new Map(Object.entries(op.fields)) });
  } else if (op.kind === 'delete') {
    state.set(op.id, { version, live: false, parent: null, fields: new Map() });
  } else {
    const fields = new Map(old?.fields);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) fields.delete(key);
      else fields.set(key, value);
    }
    state.set(op.id, { version, live: old?.live ?? false, parent: old?.parent ?? null, fields });
  }
}

function run(events) {
  /** @type {Map<string, Entry>} */
  const base = new Map();
  /** @type {Map<string, Entry>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const rebase = () => {
    view = new Map(base);
    pending = pending.filter((op) => {
      if (!valid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      apply(view, op);
      return true;
    });
  };
  const unsendAll = () => {
    for (const op of pending) op.sent = false;
  };
  const acceptsReply = (event) =>
    event.epoch === epoch && pending.length > 0 && pending[0].op === event.op && pending[0].sent;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const { op, kind, id, parent, fields } = event;
        const queued = { op, kind, id, parent, fields, sent: false };
        if (!valid(view, queued)) break;
        apply(view, queued);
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
        let inFlight = pending.filter((op) => op.sent).length;
        const ops = [];
        for (const op of pending) {
          if (inFlight >= event.max) break;
          if (op.sent) continue;
          op.sent = true;
          inFlight++;
          ops.push(op.op);
        }
        if (ops.length) sent.push({ epoch, ops });
        break;
      }
      case 'ack': {
        if (!acceptsReply(event)) break;
        const done = pending.shift();
        if (event.version > (base.get(done.id)?.version ?? 0)) {
          apply(base, done);
          base.set(done.id, { ...base.get(done.id), version: event.version });
        }
        rebase();
        break;
      }
      case 'reject':
        if (!acceptsReply(event)) break;
        dropped.push(pending.shift().op);
        rebase();
        break;
      case 'remote':
        if (event.version <= (base.get(event.id)?.version ?? 0)) break;
        base.set(event.id, event.deleted
          ? { version: event.version, live: false, parent: null, fields: new Map() }
          : { version: event.version, live: true, parent: event.parent, fields: new Map(Object.entries(event.fields)) });
        rebase();
        break;
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (!visible(view, id)) continue;
    records.push({
      id,
      parent: entry.parent,
      fields: Object.fromEntries(entry.fields),
      version: base.get(id)?.version ?? 0,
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

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
