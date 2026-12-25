import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{deleted: boolean, parent?: string|null, fields?: Record<string, Value>, version: number}} Entry
 * @typedef {{op: string, id: string, kind: 'create'|'patch'|'delete', parent?: string|null,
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

/** @param {Map<string, Entry>} view @param {string} id */
function isVisible(view, id) {
  const seen = new Set();
  let cur = id;
  for (;;) {
    if (seen.has(cur)) return false;
    const entry = view.get(cur);
    if (!entry || entry.deleted) return false;
    if (entry.parent === null || entry.parent === undefined) return true;
    seen.add(cur);
    cur = entry.parent;
  }
}

/** @param {Map<string, Entry>} view @param {Queued} op */
function applyToView(view, op) {
  if (op.kind === 'create') {
    const existing = view.get(op.id);
    if (existing && !existing.deleted) return false;
    const parent = op.parent === undefined ? null : op.parent;
    if (parent !== null && !isVisible(view, parent)) return false;
    view.set(op.id, { deleted: false, parent, fields: { ...(op.fields || {}) }, version: existing ? existing.version : 0 });
    return true;
  }
  if (!isVisible(view, op.id)) return false;
  const entry = view.get(op.id);
  if (op.kind === 'patch') {
    for (const [key, value] of Object.entries(op.fields || {})) {
      if (value === null) delete entry.fields[key];
      else entry.fields[key] = value;
    }
    return true;
  }
  if (op.kind === 'delete') {
    view.set(op.id, { deleted: true, version: entry.version });
    return true;
  }
  return false;
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Entry>} */
  const base = new Map();
  /** @type {Queued[]} */
  let pending = [];
  let view = new Map();
  const dropped = [];
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let maxEpoch = 0;

  function cloneBaseToView() {
    const next = new Map();
    for (const [id, entry] of base) {
      next.set(id, entry.deleted
        ? { deleted: true, version: entry.version }
        : { deleted: false, parent: entry.parent, fields: { ...entry.fields }, version: entry.version });
    }
    return next;
  }

  function rebase() {
    const next = cloneBaseToView();
    const survivors = [];
    for (const op of pending) {
      if (applyToView(next, op)) survivors.push(op);
      else dropped.push(op.op);
    }
    pending = survivors;
    view = next;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          id: event.id,
          kind: event.kind,
          parent: event.parent,
          fields: event.fields,
          sent: false,
        };
        if (applyToView(view, op)) {
          pending.push(op);
        }
        break;
      }
      case 'connect':
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          currentEpoch = event.epoch;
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
        let sentCount = pending.reduce((count, op) => count + (op.sent ? 1 : 0), 0);
        const batch = [];
        if (sentCount < event.max) {
          for (const op of pending) {
            if (sentCount >= event.max) break;
            if (!op.sent) {
              op.sent = true;
              sentCount++;
              batch.push(op.op);
            }
          }
        }
        if (batch.length) sent.push({ epoch: currentEpoch, ops: batch });
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (event.epoch !== currentEpoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        const baseEntry = base.get(first.id);
        const baseVersion = baseEntry ? baseEntry.version : 0;
        if (event.version > baseVersion) {
          if (first.kind === 'create') {
            base.set(first.id, {
              deleted: false,
              parent: first.parent === undefined ? null : first.parent,
              fields: { ...(first.fields || {}) },
              version: event.version,
            });
          } else if (first.kind === 'patch') {
            if (baseEntry && !baseEntry.deleted) {
              for (const [key, value] of Object.entries(first.fields || {})) {
                if (value === null) delete baseEntry.fields[key];
                else baseEntry.fields[key] = value;
              }
              baseEntry.version = event.version;
            } else if (baseEntry) {
              baseEntry.version = event.version;
            }
          } else if (first.kind === 'delete') {
            base.set(first.id, { deleted: true, version: event.version });
          }
        }
        rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (event.epoch !== currentEpoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(first.op);
        rebase();
        break;
      }
      case 'remote': {
        const baseEntry = base.get(event.id);
        const baseVersion = baseEntry ? baseEntry.version : 0;
        if (event.version <= baseVersion) break;
        if (event.deleted) {
          base.set(event.id, { deleted: true, version: event.version });
        } else {
          base.set(event.id, {
            deleted: false,
            parent: event.parent === undefined ? null : event.parent,
            fields: { ...(event.fields || {}) },
            version: event.version,
          });
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (entry.deleted) continue;
    if (!isVisible(view, id)) continue;
    const baseEntry = base.get(id);
    records.push({
      id,
      parent: entry.parent,
      fields: { ...entry.fields },
      version: baseEntry ? baseEntry.version : 0,
    });
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, entry] of base) {
    if (entry.deleted) tombstones.push({ id, version: entry.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
