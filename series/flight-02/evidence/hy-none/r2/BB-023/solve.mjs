import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent: string|null,
 *     fields: Record<string, Value>}} Row
 * @typedef {{op: string, id: string, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

class View {
  constructor(base) {
    this.rows = new Map();
    for (const [id, row] of base) {
      this.rows.set(id, {
        live: row.live, parent: row.live ? row.parent : null,
        fields: row.live ? { ...row.fields } : {},
      });
    }
    this.memo = new Map();
    this.visiting = new Set();
  }

  isLive(id) {
    const row = this.rows.get(id);
    return !!row && row.live;
  }

  visible(id) {
    if (this.memo.has(id)) return this.memo.get(id);
    if (this.visiting.has(id)) return false;
    const row = this.rows.get(id);
    if (!row || !row.live) {
      this.memo.set(id, false);
      return false;
    }
    if (row.parent === null) {
      this.memo.set(id, true);
      return true;
    }
    this.visiting.add(id);
    const result = this.visible(row.parent);
    this.visiting.delete(id);
    this.memo.set(id, result);
    return result;
  }

  apply(event) {
    this.memo = new Map();
    this.visiting = new Set();
    if (event.kind === 'create') {
      this.rows.set(event.id, {
        live: true, parent: event.parent, fields: { ...event.fields },
      });
    } else if (event.kind === 'patch') {
      let row = this.rows.get(event.id);
      if (!row) {
        row = { live: true, parent: null, fields: {} };
        this.rows.set(event.id, row);
      }
      for (const [key, value] of Object.entries(event.fields || {})) {
        if (value === null) delete row.fields[key];
        else row.fields[key] = value;
      }
    } else {
      this.rows.set(event.id, { live: false, parent: null, fields: {} });
    }
  }

  valid(event) {
    if (event.kind === 'create') {
      if (this.isLive(event.id)) return false;
      return event.parent === null || this.visible(event.parent);
    }
    return this.visible(event.id);
  }
}

function applyToBase(base, event, version) {
  let row = base.get(event.id);
  if (!row) {
    row = { version: 0, live: false, parent: null, fields: {} };
    base.set(event.id, row);
  }
  if (event.kind === 'create') {
    row.live = true;
    row.parent = event.parent;
    row.fields = { ...event.fields };
  } else if (event.kind === 'patch') {
    for (const [key, value] of Object.entries(event.fields || {})) {
      if (value === null) delete row.fields[key];
      else row.fields[key] = value;
    }
  } else {
    row.live = false;
    row.parent = null;
    row.fields = {};
  }
  row.version = version;
}

/** @param {SyncEvent[]} events */
function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const baseVersion = (id) => base.get(id)?.version ?? 0;

  function rebase() {
    const view = new View(base);
    const kept = [];
    for (const op of pending) {
      if (view.valid(op)) {
        view.apply(op);
        kept.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = kept;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = new View(base);
        for (const op of pending) view.apply(op);
        if (view.valid(event)) {
          pending.push({
            op: event.op, id: event.id, kind: event.kind,
            parent: event.parent, fields: event.fields, sent: false,
          });
        }
        break;
      }
      case 'connect':
        if (event.epoch <= maxEpoch) break;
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
        const batch = [];
        let count = pending.reduce((n, op) => n + (op.sent ? 1 : 0), 0);
        while (count < event.max) {
          const item = pending.find(op => !op.sent);
          if (!item) break;
          item.sent = true;
          count++;
          batch.push(item.op);
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote':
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
      case 'ack': {
        if (!online || event.epoch !== epoch) break;
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent) break;
        pending.shift();
        if (event.version > baseVersion(first.id)) {
          applyToBase(base, first, event.version);
        }
        rebase();
        break;
      }
      case 'reject': {
        if (!online || event.epoch !== epoch) break;
        const first = pending[0];
        if (!first || first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(first.op);
        rebase();
        break;
      }
    }
  }

  const view = new View(base);
  for (const op of pending) view.apply(op);

  const records = [];
  const tombstones = [];
  for (const [id, row] of base) {
    if (!row.live) {
      tombstones.push({ id, version: row.version });
    } else if (view.visible(id)) {
      const cur = view.rows.get(id);
      records.push({
        id, parent: cur.parent, fields: { ...cur.fields }, version: row.version,
      });
    }
  }
  records.sort(byId);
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
