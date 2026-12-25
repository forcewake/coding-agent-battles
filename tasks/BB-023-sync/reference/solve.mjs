import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent: string|null, fields: Record<string, Value>}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent: string|null,
 *   fields: Record<string, Value|null>, sent: boolean}} Op
 * @typedef {Map<string, Entry>} Store
 */

/** A chain longer than the store must repeat an id, so the counter also ends cycles. */
/** @param {Store} store @param {string} id */
function visible(store, id) {
  for (let steps = store.size; steps >= 0; steps--) {
    const entry = store.get(id);
    if (!entry?.live) return false;
    if (entry.parent === null) return true;
    id = entry.parent;
  }
  return false;
}

/** @param {Store} store @param {Op} op */
function valid(store, op) {
  if (op.kind !== 'create') return visible(store, op.id);
  return !store.get(op.id)?.live && (op.parent === null || visible(store, op.parent));
}

/** Entries are replaced, never mutated, so the view can share them with base. */
/** @param {Store} store @param {Op} op @param {number} [version] */
function apply(store, op, version) {
  const old = store.get(op.id);
  const next = version ?? old?.version ?? 0;
  if (op.kind === 'create') {
    store.set(op.id, { version: next, live: true, parent: op.parent, fields: { ...op.fields } });
  } else if (op.kind === 'delete') {
    store.set(op.id, { version: next, live: false, parent: null, fields: {} });
  } else {
    const fields = { ...old.fields };
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete fields[key];
      else fields[key] = value;
    }
    store.set(op.id, { ...old, version: next, fields });
  }
}

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function run(events) {
  /** @type {Store} */
  const base = new Map();
  /** @type {Store} */
  let view = new Map();
  /** @type {Op[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;
  const unsend = () => { for (const op of pending) op.sent = false; };
  const rebase = () => {
    view = new Map(base);
    pending = pending.filter(op => {
      if (!valid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      apply(view, op);
      return true;
    });
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = { op: event.op, kind: event.kind, id: event.id, parent: event.parent ?? null,
          fields: event.fields ?? {}, sent: false };
        if (!valid(view, op)) break;
        apply(view, op);
        pending.push(op);
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        unsend();
        break;
      case 'disconnect':
        online = false;
        unsend();
        break;
      case 'flush': {
        if (!online) break;
        let inFlight = pending.filter(op => op.sent).length;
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
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (!online || event.epoch !== epoch || !head?.sent || head.op !== event.op) break;
        pending.shift();
        if (event.type === 'reject') dropped.push(head.op);
        else if (event.version > versionOf(head.id)) apply(base, head, event.version);
        rebase();
        break;
      }
      case 'remote':
        if (event.version <= versionOf(event.id)) break;
        base.set(event.id, event.deleted
          ? { version: event.version, live: false, parent: null, fields: {} }
          : { version: event.version, live: true, parent: event.parent, fields: { ...event.fields } });
        rebase();
        break;
    }
  }

  return {
    records: [...view.keys()].filter(id => visible(view, id)).map(id => {
      const { parent, fields } = view.get(id);
      return { id, parent, fields, version: versionOf(id) };
    }).sort(byId),
    tombstones: [...base].filter(([, entry]) => !entry.live)
      .map(([id, entry]) => ({ id, version: entry.version })).sort(byId),
    pending: pending.map(op => ({ op: op.op, sent: op.sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
