import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const cloneFields = fields => ({ ...fields });
const isLive = row => row !== undefined && !row.deleted;

function visibleIds(rows) {
  const done = new Map();
  const visiting = new Set();

  function visit(id) {
    if (done.has(id)) return done.get(id);
    if (visiting.has(id)) return false;
    const row = rows.get(id);
    if (!isLive(row)) {
      done.set(id, false);
      return false;
    }
    visiting.add(id);
    const visible = row.parent === null || visit(row.parent);
    visiting.delete(id);
    done.set(id, visible);
    return visible;
  }

  for (const id of rows.keys()) visit(id);
  return done;
}

function copyRows(rows) {
  const copy = new Map();
  for (const [id, row] of rows) {
    copy.set(id, row.deleted
      ? { version: row.version, deleted: true }
      : { version: row.version, parent: row.parent, fields: cloneFields(row.fields) });
  }
  return copy;
}

function applyOp(rows, op) {
  const visible = visibleIds(rows);
  const row = rows.get(op.id);
  if (op.kind === 'create') {
    if (isLive(row) || (op.parent !== null && !visible.get(op.parent))) return false;
    rows.set(op.id, {
      version: row?.version ?? 0,
      parent: op.parent,
      fields: cloneFields(op.fields),
    });
    return true;
  }
  if (!visible.get(op.id)) return false;
  if (op.kind === 'patch') {
    const target = rows.get(op.id);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete target.fields[key];
      else target.fields[key] = value;
    }
  } else {
    rows.set(op.id, { version: row.version, deleted: true });
  }
  return true;
}

function run(events) {
  const base = new Map();
  let rows = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let acceptedEpoch = 0;
  let epoch = 0;

  function rebase() {
    rows = copyRows(base);
    const surviving = [];
    for (const op of pending) {
      if (applyOp(rows, op)) surviving.push(op);
      else dropped.push(op.op);
    }
    pending = surviving;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          id: event.id,
          kind: event.kind,
          ...(event.kind === 'create' ? { parent: event.parent, fields: cloneFields(event.fields) } : {}),
          ...(event.kind === 'patch' ? { fields: cloneFields(event.fields) } : {}),
          sent: false,
        };
        if (!applyOp(rows, op)) break;
        pending.push(op);
        break;
      }
      case 'connect':
        if (event.epoch <= acceptedEpoch) break;
        acceptedEpoch = event.epoch;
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
        const alreadySent = pending.reduce((count, op) => count + Number(op.sent), 0);
        const capacity = event.max - alreadySent;
        if (capacity <= 0) break;
        const batch = [];
        for (const op of pending) {
          if (op.sent) continue;
          op.sent = true;
          batch.push(op.op);
          if (batch.length === capacity) break;
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        const currentVersion = base.get(event.id)?.version ?? 0;
        if (event.version <= currentVersion) break;
        base.set(event.id, event.deleted
          ? { version: event.version, deleted: true }
          : {
              version: event.version,
              parent: event.parent,
              fields: cloneFields(event.fields),
            });
        rebase();
        break;
      }
      case 'ack': {
        const op = pending[0];
        if (event.epoch !== epoch || op?.op !== event.op || !op.sent) break;
        pending.shift();
        const currentVersion = base.get(op.id)?.version ?? 0;
        if (event.version > currentVersion) {
          applyOp(base, op);
          base.get(op.id).version = event.version;
        }
        rebase();
        break;
      }
      case 'reject': {
        const op = pending[0];
        if (event.epoch !== epoch || op?.op !== event.op || !op.sent) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const visible = visibleIds(rows);
  return {
    records: [...rows].filter(([id, row]) => isLive(row) && visible.get(id))
      .map(([id, row]) => ({ id, parent: row.parent, fields: row.fields, version: row.version }))
      .sort(byId),
    tombstones: [...base].filter(([, row]) => row.deleted)
      .map(([id, row]) => ({ id, version: row.version }))
      .sort(byId),
    pending: pending.map(({ op, sent }) => ({ op, sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
