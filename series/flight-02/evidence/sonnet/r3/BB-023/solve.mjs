import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{live: boolean, parent: string|null, fields: Record<string, Value>}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent?: string|null,
 *     fields?: Record<string, Value|null>, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** Null-prototype copy with `changes` applied; a null value removes the key. */
function merge(fields, changes) {
  const out = Object.assign(Object.create(null), fields);
  for (const key of Object.keys(changes)) {
    if (changes[key] === null) delete out[key];
    else out[key] = changes[key];
  }
  return out;
}

function visible(map, id) {
  const seen = new Set();
  while (id !== null) {
    if (seen.has(id)) return false;
    seen.add(id);
    const entry = map.get(id);
    if (!entry || !entry.live) return false;
    id = entry.parent;
  }
  return true;
}

/** Apply op to map if it is valid there. Entries are replaced, never mutated. */
function apply(map, op, version) {
  const entry = map.get(op.id);
  if (op.kind === 'create') {
    if (entry?.live || (op.parent !== null && !visible(map, op.parent))) return false;
    map.set(op.id, { live: true, parent: op.parent, fields: merge({}, op.fields), version });
  } else {
    if (!visible(map, op.id)) return false;
    if (op.kind === 'patch') {
      map.set(op.id, { ...entry, fields: merge(entry.fields, op.fields), version });
    } else {
      map.set(op.id, { live: false, parent: null, fields: {}, version });
    }
  }
  return true;
}

function run(events) {
  const base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;
  const unsendAll = () => { for (const op of pending) op.sent = false; };
  const rebase = () => {
    view = new Map(base);
    pending = pending.filter(op => {
      if (apply(view, op, versionOf(op.id))) return true;
      dropped.push(op.op);
      return false;
    });
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = { op: event.op, kind: event.kind, id: event.id, parent: event.parent,
          fields: event.fields, sent: false };
        if (apply(view, op, versionOf(op.id))) pending.push(op);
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
        const batch = pending.filter(op => !op.sent).slice(0, Math.max(room, 0));
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'remote':
        if (event.version <= versionOf(event.id)) break;
        base.set(event.id, event.deleted
          ? { live: false, parent: null, fields: {}, version: event.version }
          : { live: true, parent: event.parent, fields: merge({}, event.fields), version: event.version });
        rebase();
        break;
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (event.epoch !== epoch || !head || head.op !== event.op || !head.sent) break;
        pending.shift();
        if (event.type === 'reject') dropped.push(head.op);
        else if (event.version > versionOf(head.id)) apply(base, head, event.version);
        rebase();
        break;
      }
    }
  }

  return {
    records: [...view.keys()]
      .filter(id => visible(view, id))
      .map(id => {
        const { parent, fields } = view.get(id);
        return { id, parent, fields, version: versionOf(id) };
      })
      .sort(byId),
    tombstones: [...base]
      .filter(([, entry]) => !entry.live)
      .map(([id, entry]) => ({ id, version: entry.version }))
      .sort(byId),
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
