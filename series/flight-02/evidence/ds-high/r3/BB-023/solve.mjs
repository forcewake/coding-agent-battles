import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Record<string, Value>, version: number}} Row
 * @typedef {{op: string, id: string, sent: boolean}} Queued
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

function isVisible(view, id) {
  const seen = new Set();
  let cur = id;
  while (cur !== null && cur !== undefined) {
    if (seen.has(cur)) return false;
    seen.add(cur);
    const node = view.get(cur);
    if (!node) return false;
    cur = node.parent;
  }
  return true;
}

function tryApplyView(view, op) {
  if (op.kind === 'create') {
    if (view.has(op.id)) return false;
    if (op.parent !== null && !isVisible(view, op.parent)) return false;
    view.set(op.id, { parent: op.parent, fields: { ...op.fields } });
    return true;
  }
  if (!isVisible(view, op.id)) return false;
  if (op.kind === 'patch') {
    const node = view.get(op.id);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete node.fields[key];
      else node.fields[key] = value;
    }
    return true;
  }
  view.delete(op.id);
  return true;
}

function buildView(base) {
  const view = new Map();
  for (const [id, entry] of base) {
    if (entry.live) view.set(id, { parent: entry.parent, fields: { ...entry.fields } });
  }
  return view;
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map();
  /** @type {any[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;
  let view = new Map();

  const baseVersion = (id) => {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  };

  function rebase() {
    view = buildView(base);
    const next = [];
    for (const item of pending) {
      if (tryApplyView(view, item)) next.push(item);
      else dropped.push(item.op);
    }
    pending = next;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const item = {
          op: event.op,
          id: event.id,
          kind: event.kind,
          parent: event.parent,
          fields: event.fields ? { ...event.fields } : undefined,
          sent: false,
        };
        if (tryApplyView(view, item)) pending.push(item);
        break;
      }
      case 'connect': {
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          epoch = event.epoch;
          online = true;
          for (const item of pending) item.sent = false;
        }
        break;
      }
      case 'disconnect': {
        online = false;
        for (const item of pending) item.sent = false;
        break;
      }
      case 'flush': {
        if (!online) break;
        let sentCount = pending.reduce((n, item) => n + (item.sent ? 1 : 0), 0);
        const batch = [];
        while (sentCount < event.max) {
          const next = pending.find(item => !item.sent);
          if (!next) break;
          next.sent = true;
          sentCount++;
          batch.push(next.op);
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (event.version > baseVersion(event.id)) {
          if (event.deleted) {
            base.set(event.id, { live: false, version: event.version });
          } else {
            base.set(event.id, {
              live: true,
              version: event.version,
              parent: event.parent,
              fields: { ...event.fields },
            });
          }
          rebase();
        }
        break;
      }
      case 'ack':
      case 'reject': {
        const first = pending[0];
        if (event.epoch !== epoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        if (event.type === 'reject') {
          dropped.push(event.op);
        } else if (event.version > baseVersion(first.id)) {
          if (first.kind === 'create') {
            base.set(first.id, {
              live: true,
              version: event.version,
              parent: first.parent,
              fields: { ...first.fields },
            });
          } else if (first.kind === 'patch') {
            const entry = base.get(first.id);
            if (entry && entry.live) {
              for (const [key, value] of Object.entries(first.fields)) {
                if (value === null) delete entry.fields[key];
                else entry.fields[key] = value;
              }
              entry.version = event.version;
            }
          } else {
            base.set(first.id, { live: false, version: event.version });
          }
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, node] of view) {
    if (isVisible(view, id)) {
      records.push({ id, parent: node.parent, fields: node.fields, version: baseVersion(id) });
    }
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
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
