import { readFileSync } from 'node:fs';

/**
 * @typedef {string|number|boolean} Value
 * @typedef {{parent: string|null, fields: Map<string, Value>}} Live  never mutated
 * @typedef {{version: number, live: Live|null}} Entry  live is null for a tombstone
 * @typedef {{op: string, kind: 'create'|'patch'|'delete', id: string,
 *     parent?: string|null, fields?: Record<string, Value|null>}} Op
 * @typedef {{op: Op, sent: boolean}} Queued
 */

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** @returns {Live} */
const makeLive = ({ parent, fields }) => ({ parent, fields: new Map(Object.entries(fields)) });

/** Whether `id` is live and its parents lead to null, given live records only. */
function isVisible(view, id) {
  let steps = view.size;
  for (let at = id; at !== null; steps--) {
    const row = view.get(at);
    if (!row || steps <= 0) return false; // missing parent or a cycle
    at = row.parent;
  }
  return true;
}

/** @param {Map<string, Live>} view @param {Op} op */
function isValid(view, op) {
  if (op.kind === 'create') {
    return !view.has(op.id) && (op.parent === null || isVisible(view, op.parent));
  }
  return isVisible(view, op.id);
}

/** The live record an op leaves behind, or null for a deletion. */
function outcome(live, op) {
  if (op.kind === 'delete') return null;
  if (op.kind === 'create') return makeLive(op);
  const fields = new Map(live.fields);
  for (const [key, value] of Object.entries(op.fields)) {
    if (value === null) fields.delete(key);
    else fields.set(key, value);
  }
  return { parent: live.parent, fields };
}

function applyTo(view, op) {
  const live = outcome(view.get(op.id), op);
  if (live) view.set(op.id, live);
  else view.delete(op.id);
}

function run(events) {
  /** @type {Map<string, Entry>} */
  const base = new Map();
  /** @type {Map<string, Live>} */
  let view = new Map();
  /** @type {Queued[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  const versionOf = id => base.get(id)?.version ?? 0;

  function rebase() {
    view = new Map();
    for (const [id, { live }] of base) if (live) view.set(id, live);
    pending = pending.filter(({ op }) => {
      if (!isValid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      applyTo(view, op);
      return true;
    });
  }

  const unsendAll = () => {
    for (const item of pending) item.sent = false;
  };

  const accepts = event => online && event.epoch === epoch
    && pending.length > 0 && pending[0].sent && pending[0].op.op === event.op;

  for (const event of events) {
    switch (event.type) {
      case 'local':
        if (!isValid(view, event)) break;
        applyTo(view, event);
        pending.push({ op: event, sent: false });
        break;
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        unsendAll();
        break;
      case 'disconnect':
        online = false;
        unsendAll();
        break;
      case 'flush': {
        if (!online) break;
        const room = event.max - pending.filter(item => item.sent).length;
        if (room <= 0) break;
        const batch = pending.filter(item => !item.sent).slice(0, room);
        for (const item of batch) item.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(item => item.op.op) });
        break;
      }
      case 'remote':
        if (event.version <= versionOf(event.id)) break;
        base.set(event.id, {
          version: event.version,
          live: event.deleted ? null : makeLive(event),
        });
        rebase();
        break;
      case 'ack': {
        if (!accepts(event)) break;
        const { op } = pending.shift();
        if (event.version > versionOf(op.id)) {
          base.set(op.id, {
            version: event.version,
            live: outcome(base.get(op.id)?.live, op),
          });
        }
        rebase();
        break;
      }
      case 'reject':
        if (!accepts(event)) break;
        dropped.push(pending.shift().op.op);
        rebase();
        break;
    }
  }

  return {
    records: [...view]
      .filter(([id]) => isVisible(view, id))
      .map(([id, { parent, fields }]) => ({
        id, parent, fields: Object.fromEntries(fields), version: versionOf(id),
      }))
      .sort(byId),
    tombstones: [...base]
      .filter(([, entry]) => !entry.live)
      .map(([id, { version }]) => ({ id, version }))
      .sort(byId),
    pending: pending.map(({ op, sent }) => ({ op: op.op, sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
