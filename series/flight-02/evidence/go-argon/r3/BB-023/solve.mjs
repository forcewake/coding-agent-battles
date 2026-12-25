import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{deleted: true, version: number} | {deleted: false, parent: string|null, fields: Record<string, Value>, version: number}} BaseEntry
 * @typedef {{deleted: true} | {deleted: false, parent: string|null, fields: Record<string, Value>}} ViewEntry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent?: string|null, fields?: Record<string, Value|null>, sent: boolean}} Queued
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

/**
 * @param {Map<string, ViewEntry | BaseEntry>} state
 * @param {string} id
 */
function isVisible(state, id) {
  const limit = state.size;
  /** @type {string|null} */
  let curr = id;
  let steps = 0;
  while (curr !== null) {
    if (steps > limit) return false;
    const entry = state.get(curr);
    if (!entry || entry.deleted) return false;
    curr = entry.parent;
    steps++;
  }
  return true;
}

/**
 * @param {Map<string, ViewEntry>} view
 * @param {Queued} op
 */
function isValidOp(view, op) {
  if (op.kind === 'create') {
    const entry = view.get(op.id);
    const isLive = entry !== undefined && !entry.deleted;
    if (isLive) return false;
    return op.parent === null || isVisible(view, /** @type {string} */ (op.parent));
  }
  return isVisible(view, op.id);
}

/**
 * @param {Map<string, ViewEntry>} view
 * @param {Queued} op
 */
function applyToView(view, op) {
  if (op.kind === 'create') {
    view.set(op.id, {
      deleted: false,
      parent: /** @type {string|null} */ (op.parent),
      fields: /** @type {Record<string, Value>} */ ({ ...op.fields }),
    });
  } else if (op.kind === 'patch') {
    const entry = view.get(op.id);
    if (entry && !entry.deleted && op.fields) {
      for (const [k, v] of Object.entries(op.fields)) {
        if (v === null) delete entry.fields[k];
        else entry.fields[k] = v;
      }
    }
  } else {
    view.set(op.id, { deleted: true });
  }
}

/**
 * @param {Map<string, BaseEntry>} base
 * @param {Queued} op
 * @param {number} version
 */
function applyToBase(base, op, version) {
  if (op.kind === 'create') {
    base.set(op.id, {
      deleted: false,
      parent: /** @type {string|null} */ (op.parent),
      fields: /** @type {Record<string, Value>} */ ({ ...op.fields }),
      version,
    });
  } else if (op.kind === 'patch') {
    const entry = base.get(op.id);
    if (entry && !entry.deleted) {
      if (op.fields) {
        for (const [k, v] of Object.entries(op.fields)) {
          if (v === null) delete entry.fields[k];
          else entry.fields[k] = v;
        }
      }
      entry.version = version;
    }
  } else {
    base.set(op.id, { deleted: true, version });
  }
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, BaseEntry>} */
  const base = new Map();
  /** @type {Map<string, ViewEntry>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  /** @type {string[]} */
  const dropped = [];
  /** @type {{epoch: number, ops: string[]}[]} */
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let maxAcceptedEpoch = 0;

  function rebase() {
    /** @type {Map<string, ViewEntry>} */
    const nextView = new Map();
    for (const [id, entry] of base) {
      if (entry.deleted) {
        nextView.set(id, { deleted: true });
      } else {
        nextView.set(id, {
          deleted: false,
          parent: entry.parent,
          fields: { ...entry.fields },
        });
      }
    }
    /** @type {Queued[]} */
    const nextPending = [];
    for (const op of pending) {
      if (isValidOp(nextView, op)) {
        applyToView(nextView, op);
        nextPending.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    view = nextView;
    pending = nextPending;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        /** @type {Queued} */
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.kind === 'create' ? event.parent : undefined,
          fields: event.fields ? { ...event.fields } : undefined,
          sent: false,
        };
        if (isValidOp(view, op)) {
          applyToView(view, op);
          pending.push(op);
        }
        break;
      }
      case 'connect': {
        if (event.epoch <= maxAcceptedEpoch) break;
        maxAcceptedEpoch = event.epoch;
        currentEpoch = event.epoch;
        online = true;
        for (const p of pending) p.sent = false;
        break;
      }
      case 'disconnect': {
        online = false;
        for (const p of pending) p.sent = false;
        break;
      }
      case 'flush': {
        if (!online) break;
        let sentCount = 0;
        for (const p of pending) {
          if (p.sent) sentCount++;
        }
        /** @type {string[]} */
        const newlySent = [];
        for (const p of pending) {
          if (sentCount >= event.max) break;
          if (!p.sent) {
            p.sent = true;
            sentCount++;
            newlySent.push(p.op);
          }
        }
        if (newlySent.length > 0) {
          sent.push({ epoch: currentEpoch, ops: newlySent });
        }
        break;
      }
      case 'remote': {
        const baseVer = base.get(event.id)?.version ?? 0;
        if (event.version <= baseVer) break;
        if (event.deleted) {
          base.set(event.id, { deleted: true, version: event.version });
        } else {
          base.set(event.id, {
            deleted: false,
            parent: /** @type {string|null} */ (event.parent),
            fields: { ...event.fields },
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (!online || event.epoch !== currentEpoch) break;
        if (pending.length === 0 || pending[0].op !== event.op || !pending[0].sent) break;
        const op = /** @type {Queued} */ (pending.shift());
        const baseVer = base.get(op.id)?.version ?? 0;
        if (event.version > baseVer) {
          applyToBase(base, op, event.version);
        }
        rebase();
        break;
      }
      case 'reject': {
        if (!online || event.epoch !== currentEpoch) break;
        if (pending.length === 0 || pending[0].op !== event.op || !pending[0].sent) break;
        const op = /** @type {Queued} */ (pending.shift());
        dropped.push(op.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (!entry.deleted && isVisible(view, id)) {
      records.push({
        id,
        parent: entry.parent,
        fields: entry.fields,
        version: base.get(id)?.version ?? 0,
      });
    }
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, entry] of base) {
    if (entry.deleted) {
      tombstones.push({ id, version: entry.version });
    }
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
