import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{live: boolean, parent: string|null, fields: Record<string, Value>|null, version: number}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent: string|null,
 *     fields: Record<string, Value|null>|undefined, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** Copy fields into a prototype-free object so any key (even "__proto__") is plain data. */
function copyFields(source) {
  const out = Object.create(null);
  if (source) for (const key of Object.keys(source)) out[key] = source[key];
  return out;
}

/** @param {Map<string, Entry>} state @param {string|null} id */
function visible(state, id) {
  let steps = 0;
  const limit = state.size;
  let cur = id;
  while (cur !== null && cur !== undefined) {
    const entry = state.get(cur);
    if (!entry || !entry.live) return false;
    if (++steps > limit) return false; // parent cycle
    cur = entry.parent;
  }
  return true;
}

/** @param {Map<string, Entry>} state @param {Queued} op */
function valid(state, op) {
  if (op.kind === 'create') {
    const entry = state.get(op.id);
    if (entry && entry.live) return false;
    return op.parent === null || visible(state, op.parent);
  }
  return visible(state, op.id);
}

/**
 * Apply an op to a state. Entries are never mutated in place, so states may share them.
 * @param {Map<string, Entry>} state @param {Queued} op @param {number} [version]
 */
function applyOp(state, op, version) {
  const prev = state.get(op.id);
  const ver = version !== undefined ? version : prev ? prev.version : 0;
  if (op.kind === 'create') {
    state.set(op.id, { live: true, parent: op.parent, fields: copyFields(op.fields), version: ver });
  } else if (op.kind === 'patch') {
    const fields = copyFields(prev && prev.live ? prev.fields : null);
    const patch = op.fields || {};
    for (const key of Object.keys(patch)) {
      if (patch[key] === null) delete fields[key];
      else fields[key] = patch[key];
    }
    state.set(op.id, { live: true, parent: prev && prev.live ? prev.parent : null, fields, version: ver });
  } else {
    state.set(op.id, { live: false, parent: null, fields: null, version: ver });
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
  let maxEpoch = 0;

  const baseVersion = id => {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  };

  const rebase = () => {
    view = new Map(base);
    const keep = [];
    for (const op of pending) {
      if (valid(view, op)) {
        applyOp(view, op);
        keep.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = keep;
  };

  const acceptReply = event =>
    online && event.epoch === epoch && pending.length > 0 &&
    pending[0].op === event.op && pending[0].sent;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        /** @type {Queued} */
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.parent === undefined ? null : event.parent,
          fields: event.kind === 'delete' ? undefined : copyFields(event.fields),
          sent: false,
        };
        if (!valid(view, op)) break;
        applyOp(view, op);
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
          base.set(event.id, { live: false, parent: null, fields: null, version: event.version });
        } else {
          base.set(event.id, {
            live: true,
            parent: event.parent === undefined ? null : event.parent,
            fields: copyFields(event.fields),
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (!acceptReply(event)) break;
        const op = pending.shift();
        if (event.version > baseVersion(op.id)) applyOp(base, op, event.version);
        rebase();
        break;
      }
      case 'reject': {
        if (!acceptReply(event)) break;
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
    records.push({ id, parent: entry.parent, fields: entry.fields, version: baseVersion(id) });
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
