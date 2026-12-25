import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Record<string, Value>, version: number}} Row
 * @typedef {{op: string, id: string, kind: string, parent?: string|null,
 *     fields?: Record<string, Value|null>, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function cloneBase(base) {
  const view = new Map();
  for (const [id, e] of base) {
    view.set(id, e.deleted
      ? { deleted: true, version: e.version }
      : { parent: e.parent, fields: { ...e.fields }, version: e.version });
  }
  return view;
}

function isLive(rec) {
  return !!rec && !rec.deleted;
}

function visible(id, view, chain) {
  const rec = view.get(id);
  if (!rec || rec.deleted) return false;
  if (rec.parent == null) return true;
  if (chain.has(id)) return false;
  chain.add(id);
  return visible(rec.parent, view, chain);
}

function applyOp(op, map) {
  if (op.kind === 'create') {
    map.set(op.id, { parent: op.parent, fields: { ...(op.fields ?? {}) }, version: 0 });
  } else if (op.kind === 'patch') {
    const rec = map.get(op.id);
    if (isLive(rec)) {
      for (const [key, value] of Object.entries(op.fields ?? {})) {
        if (value === null) delete rec.fields[key];
        else rec.fields[key] = value;
      }
    }
  } else {
    map.set(op.id, { deleted: true, version: 0 });
  }
}

/** @param {any[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const valid = (op, view) => {
    const rec = view.get(op.id);
    if (op.kind === 'create') {
      if (isLive(rec)) return false;
      if (op.parent == null) return true;
      return visible(op.parent, view, new Set());
    }
    return visible(op.id, view, new Set());
  };

  const applyToBase = (op, version) => {
    if (op.kind === 'create') {
      base.set(op.id, { parent: op.parent, fields: { ...(op.fields ?? {}) }, version });
    } else if (op.kind === 'patch') {
      const rec = base.get(op.id);
      if (isLive(rec)) {
        for (const [key, value] of Object.entries(op.fields ?? {})) {
          if (value === null) delete rec.fields[key];
          else rec.fields[key] = value;
        }
        rec.version = version;
      }
    } else {
      base.set(op.id, { deleted: true, version });
    }
  };

  const rebase = () => {
    const view = cloneBase(base);
    const kept = [];
    for (const op of pending) {
      if (valid(op, view)) {
        applyOp(op, view);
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
        const view = cloneBase(base);
        for (const op of pending) applyOp(op, view);
        if (valid(event, view)) {
          pending.push({
            op: event.op,
            id: event.id,
            kind: event.kind,
            parent: event.parent ?? null,
            fields: event.fields,
            sent: false,
          });
        }
        break;
      }
      case 'connect':
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          epoch = event.epoch;
          online = true;
          for (const op of pending) op.sent = false;
        }
        break;
      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        let nSent = 0;
        for (const op of pending) if (op.sent) nSent += 1;
        const batch = [];
        for (const op of pending) {
          if (nSent >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            batch.push(op.op);
            nSent += 1;
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        const cur = base.get(event.id);
        if (!cur || event.version > cur.version) {
          if (event.deleted) base.set(event.id, { deleted: true, version: event.version });
          else base.set(event.id, {
            parent: event.parent,
            fields: { ...event.fields },
            version: event.version,
          });
          rebase();
        }
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent || event.epoch !== epoch) break;
        pending = pending.slice(1);
        const cur = base.get(first.id);
        if (event.version > (cur ? cur.version : 0)) {
          applyToBase(first, event.version);
        }
        rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent || event.epoch !== epoch) break;
        pending = pending.slice(1);
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const view = cloneBase(base);
  for (const op of pending) applyOp(op, view);
  const records = [];
  for (const [id, rec] of view) {
    if (!rec.deleted && visible(id, view, new Set())) {
      records.push({
        id,
        parent: rec.parent,
        fields: rec.fields,
        version: base.get(id)?.version ?? 0,
      });
    }
  }
  records.sort(byId);
  const tombstones = [];
  for (const [id, rec] of base) {
    if (rec.deleted) tombstones.push({ id, version: rec.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(({ op, sent: s }) => ({ op, sent: s })),
    dropped,
    sent,
  };
}

/** @type {any[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
