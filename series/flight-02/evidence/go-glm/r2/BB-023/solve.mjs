import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent: string|null, fields: Record<string, Value>}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string,
 *     parent?: string|null, fields?: Record<string, Value|null>, sent: boolean}} Queued
 * @typedef {Map<string, Entry>} State
 */

/** Is the id live with a visible parent chain in this state? */
function visibleIn(state, id, seen) {
  const entry = state.get(id);
  if (!entry || !entry.live) return false;
  if (entry.parent === null) return true;
  if (seen.has(id)) return false;
  seen.add(id);
  return visibleIn(state, entry.parent, seen);
}

/** Would this op be valid if replayed next against the given state? */
function validIn(state, op) {
  if (op.kind === 'create') {
    if (state.get(op.id)?.live) return false;
    return op.parent === null || visibleIn(state, op.parent, new Set());
  }
  return visibleIn(state, op.id, new Set());
}

/** Apply a valid op to a mutable state, keeping base versions untouched. */
function applyTo(state, op) {
  if (op.kind === 'create') {
    state.set(op.id, {
      version: state.get(op.id)?.version ?? 0,
      live: true,
      parent: op.parent,
      fields: { ...op.fields },
    });
  } else if (op.kind === 'patch') {
    const entry = state.get(op.id);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete entry.fields[key];
      else entry.fields[key] = value;
    }
  } else {
    const entry = state.get(op.id);
    state.set(op.id, { version: entry.version, live: false, parent: null, fields: {} });
  }
}

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** @param {Array<any>} events */
function run(events) {
  /** @type {State} */
  const base = new Map();
  /** @type {Queued[]} */
  let pending = [];
  /** @type {State} */
  let view = new Map();
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const baseVersion = (id) => base.get(id)?.version ?? 0;

  /** Rebuild the view from base, dropping ops that are invalid at their turn. */
  function rebase() {
    /** @type {State} */
    const next = new Map();
    for (const [id, entry] of base) {
      next.set(id, { ...entry, fields: { ...entry.fields } });
    }
    const kept = [];
    for (const op of pending) {
      if (validIn(next, op)) {
        applyTo(next, op);
        kept.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = kept;
    view = next;
  }

  /** Commit an acknowledged op straight into the base at the server version. */
  function applyToBase(op, version) {
    if (op.kind === 'create') {
      base.set(op.id, { version, live: true, parent: op.parent, fields: { ...op.fields } });
    } else if (op.kind === 'patch') {
      const entry = base.get(op.id);
      for (const [key, value] of Object.entries(op.fields)) {
        if (value === null) delete entry.fields[key];
        else entry.fields[key] = value;
      }
      entry.version = version;
    } else {
      base.set(op.id, { version, live: false, parent: null, fields: {} });
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op, kind: event.kind, id: event.id,
          parent: event.parent, fields: event.fields, sent: false,
        };
        if (validIn(view, op)) {
          pending.push(op);
          applyTo(view, op);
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
        const batch = [];
        let count = pending.reduce((n, op) => n + (op.sent ? 1 : 0), 0);
        for (const op of pending) {
          if (count >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            batch.push(op.op);
            count++;
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { version: event.version, live: false, parent: null, fields: {} });
        } else {
          base.set(event.id, {
            version: event.version, live: true,
            parent: event.parent, fields: { ...event.fields },
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (event.epoch !== epoch) break;
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent) break;
        pending = pending.slice(1);
        if (event.version > baseVersion(first.id)) {
          applyToBase(first, event.version);
        }
        rebase();
        break;
      }
      case 'reject': {
        if (event.epoch !== epoch) break;
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent) break;
        pending = pending.slice(1);
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (entry.live && visibleIn(view, id, new Set())) {
      records.push({ id, parent: entry.parent, fields: entry.fields, version: entry.version });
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
    pending: pending.map(({ op, sent: isSent }) => ({ op, sent: isSent })),
    dropped,
    sent,
  };
}

/** @type {Array<any>[]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
