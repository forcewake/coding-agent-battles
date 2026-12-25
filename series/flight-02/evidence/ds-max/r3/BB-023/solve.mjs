import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function isVisible(view, id) {
  const seen = new Set();
  let cur = id;
  while (true) {
    if (seen.has(cur)) return false;
    seen.add(cur);
    const row = view.get(cur);
    if (!row) return false;
    if (row.parent === null) return true;
    cur = row.parent;
  }
}

function valid(view, op) {
  if (op.kind === 'create') {
    if (view.has(op.id)) return false;
    return op.parent === null || isVisible(view, op.parent);
  }
  const row = view.get(op.id);
  if (!row) return false;
  // A live entry can still be invisible because of a parent cycle.
  if (!isVisible(view, op.id)) return false;
  return true;
}

function applyToView(view, op) {
  if (op.kind === 'create') {
    view.set(op.id, { parent: op.parent, fields: { ...op.fields } });
  } else if (op.kind === 'patch') {
    const row = view.get(op.id);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete row.fields[key];
      else row.fields[key] = value;
    }
  } else {
    view.delete(op.id);
  }
}

/** @param {any[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map();
  /** @type {any[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let maxEpoch = 0;

  function baseVersion(id) {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  }

  function makeView() {
    const view = new Map();
    for (const [id, entry] of base) {
      if (!entry.deleted) {
        view.set(id, { parent: entry.parent, fields: { ...entry.fields } });
      }
    }
    return view;
  }

  function rebase() {
    const view = makeView();
    const survivors = [];
    for (const op of pending) {
      if (valid(view, op)) {
        applyToView(view, op);
        survivors.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = survivors;
    return view;
  }

  function applyToBase(op, version) {
    if (op.kind === 'create') {
      base.set(op.id, {
        deleted: false,
        parent: op.parent,
        fields: { ...op.fields },
        version,
      });
    } else if (op.kind === 'patch') {
      const entry = base.get(op.id);
      if (entry && !entry.deleted) {
        const fields = { ...entry.fields };
        for (const [key, value] of Object.entries(op.fields)) {
          if (value === null) delete fields[key];
          else fields[key] = value;
        }
        base.set(op.id, {
          deleted: false,
          parent: entry.parent,
          fields,
          version,
        });
      } else {
        base.set(op.id, { deleted: true, version });
      }
    } else {
      base.set(op.id, { deleted: true, version });
    }
  }

  let view = makeView();

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = { op: event.op, kind: event.kind, id: event.id };
        if (event.kind === 'create') {
          op.parent = event.parent;
          op.fields = { ...event.fields };
        } else if (event.kind === 'patch') {
          op.fields = { ...event.fields };
        }
        if (valid(view, op)) {
          applyToView(view, op);
          pending.push({ ...op, sent: false });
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
        let marked = pending.filter(op => op.sent).length;
        const ops = [];
        for (const op of pending) {
          if (marked >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            marked++;
            ops.push(op.op);
          }
        }
        if (ops.length) sent.push({ epoch: currentEpoch, ops });
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { deleted: true, version: event.version });
        } else {
          base.set(event.id, {
            deleted: false,
            parent: event.parent,
            fields: { ...event.fields },
            version: event.version,
          });
        }
        view = rebase();
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (event.epoch !== currentEpoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        if (event.version > baseVersion(first.id)) {
          applyToBase(first, event.version);
        }
        view = rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (event.epoch !== currentEpoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(event.op);
        view = rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, row] of view) {
    if (isVisible(view, id)) {
      records.push({
        id,
        parent: row.parent,
        fields: { ...row.fields },
        version: baseVersion(id),
      });
    }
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

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
