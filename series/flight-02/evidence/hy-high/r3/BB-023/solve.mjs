import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{live: boolean, parent?: string|null, fields?: Record<string, Value>, version: number}} Row
 * @typedef {{op: string, id: string, kind: 'create'|'patch'|'delete',
 *     parent?: string|null, fields?: Record<string, Value|null>, sent: boolean}} Queued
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

const cloneRow = (row) => ({
  live: row.live,
  parent: row.parent,
  fields: row.fields ? { ...row.fields } : undefined,
  version: row.version,
});

/** Walk the parent chain; false on missing, dead, or cyclic ancestors. */
function isVisible(view, id) {
  const seen = new Set();
  let cur = id;
  while (true) {
    if (seen.has(cur)) return false;
    seen.add(cur);
    const row = view.get(cur);
    if (!row || !row.live) return false;
    if (row.parent === null) return true;
    cur = row.parent;
  }
}

function valid(view, op) {
  if (op.kind === 'create') {
    const row = view.get(op.id);
    if (row && row.live) return false;
    return op.parent === null || isVisible(view, op.parent);
  }
  return isVisible(view, op.id);
}

function patchFields(fields, changes) {
  for (const [key, value] of Object.entries(changes)) {
    if (value === null) delete fields[key];
    else fields[key] = value;
  }
}

function applyOp(view, op, base) {
  if (op.kind === 'create') {
    view.set(op.id, {
      live: true,
      parent: op.parent,
      fields: { ...op.fields },
      version: base.get(op.id)?.version ?? 0,
    });
  } else if (op.kind === 'patch') {
    patchFields(view.get(op.id).fields, op.fields);
  } else {
    view.set(op.id, {
      live: false,
      version: base.get(op.id)?.version ?? 0,
    });
  }
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Row>} */
  const base = new Map();
  /** @type {Map<string, Row>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const rebase = () => {
    view = new Map([...base].map(([id, row]) => [id, cloneRow(row)]));
    const keep = [];
    for (const q of pending) {
      if (!valid(view, q)) {
        dropped.push(q.op);
        continue;
      }
      applyOp(view, q, base);
      keep.push(q);
    }
    pending = keep;
  };

  const baseVersion = (id) => base.get(id)?.version ?? 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const q = {
          op: event.op,
          id: event.id,
          kind: event.kind,
          parent: event.parent,
          fields: event.fields,
          sent: false,
        };
        if (!valid(view, q)) break;
        applyOp(view, q, base);
        pending.push(q);
        break;
      }
      case 'connect': {
        if (event.epoch <= maxEpoch) break;
        maxEpoch = event.epoch;
        epoch = event.epoch;
        online = true;
        for (const q of pending) q.sent = false;
        break;
      }
      case 'disconnect': {
        online = false;
        for (const q of pending) q.sent = false;
        break;
      }
      case 'flush': {
        if (!online) break;
        let alreadySent = 0;
        for (const q of pending) if (q.sent) alreadySent++;
        const batch = [];
        for (const q of pending) {
          if (alreadySent >= event.max) break;
          if (!q.sent) {
            q.sent = true;
            alreadySent++;
            batch.push(q.op);
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { live: false, version: event.version });
        } else {
          base.set(event.id, {
            live: true,
            parent: event.parent,
            fields: { ...event.fields },
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (!online || event.epoch !== epoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        if (event.version > baseVersion(first.id)) {
          if (first.kind === 'create') {
            base.set(first.id, {
              live: true,
              parent: first.parent,
              fields: { ...first.fields },
              version: event.version,
            });
          } else if (first.kind === 'patch') {
            const row = base.get(first.id);
            if (row && row.live) {
              patchFields(row.fields, first.fields);
              row.version = event.version;
            }
          } else {
            base.set(first.id, { live: false, version: event.version });
          }
        }
        rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (!online || event.epoch !== epoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(first.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  const tombstones = [];
  for (const [id, row] of base) {
    if (!row.live) tombstones.push({ id, version: row.version });
  }
  for (const [id, row] of view) {
    if (row.live && isVisible(view, id)) {
      records.push({ id, parent: row.parent, fields: row.fields, version: baseVersion(id) });
    }
  }
  records.sort(byId);
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(({ op, sent: isSent }) => ({ op, sent: isSent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
