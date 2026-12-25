import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Record<string, Value>, version: number}|{deleted: true, version: number}} Row
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string,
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

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, Row>} */
  const base = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let latestAcceptedEpoch = 0;

  const cloneBase = () => {
    const view = new Map();
    for (const [id, row] of base) {
      if ('deleted' in row) view.set(id, { deleted: true, version: row.version });
      else view.set(id, {
        parent: row.parent,
        fields: { ...row.fields },
        version: row.version,
      });
    }
    return view;
  };

  const visibleIds = (view) => {
    const visible = new Set();
    const visiting = new Set();

    const visit = (id) => {
      if (visible.has(id)) return true;
      if (visiting.has(id)) return false;
      const row = view.get(id);
      if (!row || 'deleted' in row) return false;
      visiting.add(id);
      let result = row.parent === null;
      if (row.parent !== null) result = visit(row.parent);
      visiting.delete(id);
      if (result) visible.add(id);
      return result;
    };

    for (const id of view.keys()) visit(id);
    return visible;
  };

  const rebase = () => {
    const view = cloneBase();
    const surviving = [];

    for (const op of pending) {
      const row = view.get(op.id);
      const visible = visibleIds(view);
      let valid = false;

      if (op.kind === 'create') {
        if (!row || 'deleted' in row) {
          if (op.parent === null || (op.parent !== undefined && visible.has(op.parent))) {
            view.set(op.id, {
              parent: op.parent === undefined ? null : op.parent,
              fields: { ...(op.fields || {}) },
              version: 0,
            });
            valid = true;
          }
        } else if (op.parent === null) {
          // A live id makes create invalid even if op.parent is null.
          valid = false;
        }
      } else if (row && !('deleted' in row) && visible.has(op.id)) {
        if (op.kind === 'patch') {
          for (const [key, value] of Object.entries(op.fields || {})) {
            if (value === null) delete row.fields[key];
            else row.fields[key] = value;
          }
          valid = true;
        } else {
          view.set(op.id, { deleted: true, version: row.version });
          valid = true;
        }
      }

      if (valid) surviving.push(op);
      else dropped.push(op.op);
    }

    pending = surviving;
    return view;
  };

  let view = rebase();

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const row = view.get(event.id);
        const visible = visibleIds(view);
        let valid = false;

        if (event.kind === 'create') {
          if (!row || 'deleted' in row) {
            if (event.parent === null || (event.parent !== undefined && visible.has(event.parent))) {
              valid = true;
            }
          }
        } else if (row && !('deleted' in row) && visible.has(event.id)) {
          valid = true;
        }

        if (!valid) break;

        pending.push({
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.parent,
          fields: event.fields ? { ...event.fields } : undefined,
          sent: false,
        });
        view = rebase();
        break;
      }

      case 'connect':
        if (event.epoch <= latestAcceptedEpoch) break;
        latestAcceptedEpoch = event.epoch;
        online = true;
        epoch = event.epoch;
        for (const op of pending) op.sent = false;
        break;

      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;

      case 'flush': {
        if (!online) break;
        const batch = [];
        for (const op of pending) {
          if (batch.length >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            batch.push(op);
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }

      case 'remote': {
        const old = base.get(event.id);
        if (old && event.version <= old.version) break;
        if (event.deleted) base.set(event.id, { deleted: true, version: event.version });
        else base.set(event.id, {
          parent: event.parent === undefined ? null : event.parent,
          fields: { ...(event.fields || {}) },
          version: event.version,
        });
        view = rebase();
        break;
      }

      case 'ack': {
        if (event.epoch !== epoch || !online) break;
        if (!pending.length) break;
        const done = pending[0];
        if (!done.sent || done.op !== event.op) break;

        pending.shift();
        const old = base.get(done.id);
        const oldVersion = old ? old.version : 0;
        if (event.version > oldVersion) {
          if (done.kind === 'create') {
            base.set(done.id, {
              parent: done.parent === undefined ? null : done.parent,
              fields: { ...(done.fields || {}) },
              version: event.version,
            });
          } else if (done.kind === 'patch') {
            const current = base.get(done.id);
            if (current && !('deleted' in current)) {
              for (const [key, value] of Object.entries(done.fields || {})) {
                if (value === null) delete current.fields[key];
                else current.fields[key] = value;
              }
              current.version = event.version;
              base.set(done.id, current);
            }
          } else {
            base.set(done.id, { deleted: true, version: event.version });
          }
        }
        view = rebase();
        break;
      }

      case 'reject':
        if (event.epoch !== epoch || !online) break;
        if (!pending.length) break;
        if (!pending[0].sent || pending[0].op !== event.op) break;
        const rejected = pending.shift();
        dropped.push(rejected.op);
        view = rebase();
        break;
    }
  }

  const records = [];
  for (const [id, row] of view) {
    if ('deleted' in row) continue;
    if (visibleIds(view).has(id)) {
      records.push({
        id,
        parent: row.parent,
        fields: { ...row.fields },
        version: base.get(id)?.version || 0,
      });
    }
  }

  const tombstones = [];
  for (const [id, row] of base) {
    if ('deleted' in row) tombstones.push({ id, version: row.version });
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
