import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{version: number, live: boolean, parent: string|null, fields: Map<string, Value>}} Entry
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string, parent: string|null,
 *     fields: [string, Value|null][], sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const versionOf = (entries, id) => entries.get(id)?.version ?? 0;

/** Live, with a chain of live parents ending at a root. Cycles are not visible. */
function visible(entries, id) {
  const seen = new Set();
  while (id !== null) {
    const entry = entries.get(id);
    if (!entry?.live || seen.has(id)) return false;
    seen.add(id);
    id = entry.parent;
  }
  return true;
}

function valid(entries, op) {
  if (op.kind !== 'create') return visible(entries, op.id);
  return !entries.get(op.id)?.live && (op.parent === null || visible(entries, op.parent));
}

/** Apply an op without mutating any entry that another map may share. */
function apply(entries, op, version) {
  const old = entries.get(op.id);
  if (op.kind === 'create') {
    const fields = new Map(op.fields.filter(([, value]) => value !== null));
    entries.set(op.id, { version, live: true, parent: op.parent, fields });
  } else if (op.kind === 'delete') {
    entries.set(op.id, { version, live: false, parent: null, fields: new Map() });
  } else {
    const fields = new Map(old.fields);
    for (const [key, value] of op.fields) {
      if (value === null) fields.delete(key);
      else fields.set(key, value);
    }
    entries.set(op.id, { ...old, version, fields });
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

  const rebase = () => {
    view = new Map(base);
    pending = pending.filter(op => {
      if (!valid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      apply(view, op, versionOf(base, op.id));
      return true;
    });
  };
  const unsend = () => {
    for (const op of pending) op.sent = false;
  };
  const acceptable = event =>
    event.epoch === epoch && pending.length > 0 && pending[0].op === event.op && pending[0].sent;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.parent ?? null,
          fields: Object.entries(event.fields ?? {}),
          sent: false,
        };
        if (!valid(view, op)) break;
        apply(view, op, versionOf(base, op.id));
        pending.push(op);
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        unsend();
        break;
      case 'disconnect':
        online = false;
        unsend();
        break;
      case 'flush': {
        if (!online) break;
        let inFlight = pending.filter(op => op.sent).length;
        const batch = [];
        for (const op of pending) {
          if (inFlight >= event.max) break;
          if (op.sent) continue;
          op.sent = true;
          inFlight++;
          batch.push(op.op);
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'ack': {
        if (!acceptable(event)) break;
        const done = pending.shift();
        if (event.version > versionOf(base, done.id)) apply(base, done, event.version);
        rebase();
        break;
      }
      case 'reject':
        if (!acceptable(event)) break;
        dropped.push(pending.shift().op);
        rebase();
        break;
      case 'remote': {
        if (event.version <= versionOf(base, event.id)) break;
        const live = !event.deleted;
        base.set(event.id, {
          version: event.version,
          live,
          parent: live ? event.parent : null,
          fields: new Map(live ? Object.entries(event.fields) : []),
        });
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (!visible(view, id)) continue;
    records.push({
      id,
      parent: entry.parent,
      fields: Object.fromEntries(entry.fields),
      version: versionOf(base, id),
    });
  }
  const tombstones = [];
  for (const [id, entry] of base) {
    if (!entry.live) tombstones.push({ id, version: entry.version });
  }

  return {
    records: records.sort(byId),
    tombstones: tombstones.sort(byId),
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
