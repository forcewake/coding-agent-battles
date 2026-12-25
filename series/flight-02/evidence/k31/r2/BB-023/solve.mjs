import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const live = entry => entry !== undefined && !entry.deleted;
const copyFields = fields => ({ ...fields });

function copyRows(rows) {
  const copy = new Map();
  for (const [id, entry] of rows) {
    copy.set(id, entry.deleted
      ? { deleted: true, version: entry.version }
      : { parent: entry.parent, fields: copyFields(entry.fields), version: entry.version });
  }
  return copy;
}

function makeVisibility(rows) {
  const memo = new Map();
  function visible(id, visiting = new Set()) {
    if (memo.has(id)) return memo.get(id);
    const entry = rows.get(id);
    if (!live(entry)) {
      memo.set(id, false);
      return false;
    }
    if (entry.parent === null) {
      memo.set(id, true);
      return true;
    }
    if (visiting.has(id)) return false;
    visiting.add(id);
    const result = visible(entry.parent, visiting);
    visiting.delete(id);
    memo.set(id, result);
    return result;
  }
  return id => visible(id);
}

function valid(op, rows, visible) {
  const entry = rows.get(op.id);
  if (op.kind === 'create') {
    return !live(entry) && (op.parent === null || visible(op.parent));
  }
  return visible(op.id);
}

function apply(rows, op) {
  const old = rows.get(op.id);
  const version = old?.version ?? 0;
  if (op.kind === 'create') {
    rows.set(op.id, { parent: op.parent, fields: copyFields(op.fields), version });
  } else if (op.kind === 'patch') {
    const entry = rows.get(op.id);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete entry.fields[key];
      else entry.fields[key] = value;
    }
  } else {
    rows.set(op.id, { deleted: true, version });
  }
}

function run(events) {
  let base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  function rebase() {
    view = copyRows(base);
    const survivors = [];
    for (const op of pending) {
      const visible = makeVisibility(view);
      if (valid(op, view, visible)) {
        apply(view, op);
        survivors.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = survivors;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op, kind: event.kind, id: event.id, sent: false,
          parent: event.parent, fields: event.fields,
        };
        const visible = makeVisibility(view);
        if (!valid(op, view, visible)) break;
        apply(view, op);
        pending.push(op);
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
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
        let count = pending.filter(op => op.sent).length;
        const batch = [];
        for (const op of pending) {
          if (count >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            count += 1;
            batch.push(op.op);
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        const old = base.get(event.id);
        if (event.version <= (old?.version ?? 0)) break;
        base.set(event.id, event.deleted
          ? { deleted: true, version: event.version }
          : { parent: event.parent, fields: copyFields(event.fields), version: event.version });
        rebase();
        break;
      }
      case 'ack': {
        const op = pending[0];
        if (event.epoch !== epoch || !op || !op.sent || op.op !== event.op) break;
        pending.shift();
        const old = base.get(op.id);
        if (event.version > (old?.version ?? 0)) {
          apply(base, op);
          base.get(op.id).version = event.version;
        }
        rebase();
        break;
      }
      case 'reject': {
        const op = pending[0];
        if (event.epoch !== epoch || !op || !op.sent || op.op !== event.op) break;
        pending.shift();
        dropped.push(op.op);
        rebase();
        break;
      }
    }
  }

  const visible = makeVisibility(view);
  const records = [];
  for (const [id, entry] of view) {
    if (visible(id)) {
      records.push({
        id, parent: entry.parent, fields: entry.fields,
        version: base.get(id)?.version ?? 0,
      });
    }
  }
  const tombstones = [];
  for (const [id, entry] of base) {
    if (entry.deleted) tombstones.push({ id, version: entry.version });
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
