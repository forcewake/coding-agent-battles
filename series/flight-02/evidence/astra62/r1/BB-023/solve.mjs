import { readFileSync } from 'node:fs';

const byId = (a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;

function visible(rows, id) {
  const seen = new Set();
  while (id !== null) {
    const row = rows.get(id);
    if (!row || row.deleted || seen.has(id)) return false;
    seen.add(id);
    id = row.parent;
  }
  return true;
}

function valid(rows, op) {
  if (op.kind !== 'create') return visible(rows, op.id);
  const old = rows.get(op.id);
  return (!old || old.deleted) && visible(rows, op.parent);
}

function apply(rows, op, version) {
  if (op.kind === 'delete') {
    rows.set(op.id, { deleted: true, version });
  } else if (op.kind === 'create') {
    rows.set(op.id, { parent: op.parent, fields: op.fields, version });
  } else {
    const row = rows.get(op.id);
    const fields = Object.assign(Object.create(null), row.fields);
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete fields[key];
      else fields[key] = value;
    }
    rows.set(op.id, { parent: row.parent, fields, version });
  }
}

function run(events) {
  const base = new Map(), dropped = [], sent = [];
  let view = new Map(), pending = [], epoch = 0, online = false;
  const version = id => base.get(id)?.version ?? 0;

  function rebase() {
    view = new Map(base);
    pending = pending.filter(op => {
      if (!valid(view, op)) {
        dropped.push(op.op);
        return false;
      }
      apply(view, op, version(op.id));
      return true;
    });
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        if (valid(view, event)) {
          apply(view, event, version(event.id));
          pending.push({ ...event, sent: false });
        }
        break;
      case 'connect':
      case 'disconnect':
        if (event.type === 'connect' && event.epoch <= epoch) break;
        online = event.type === 'connect';
        if (online) epoch = event.epoch;
        for (const op of pending) op.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        const free = event.max - pending.filter(op => op.sent).length;
        if (free <= 0) break;
        const batch = pending.filter(op => !op.sent).slice(0, free);
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'remote':
        if (event.version <= version(event.id)) break;
        base.set(event.id, event.deleted ? { deleted: true, version: event.version }
            : { parent: event.parent, fields: event.fields, version: event.version });
        rebase();
        break;
      case 'ack':
      case 'reject': {
        const first = pending[0];
        if (!online || event.epoch !== epoch || !first?.sent || event.op !== first.op) break;
        pending.shift();
        if (event.type === 'reject') dropped.push(first.op);
        else if (event.version > version(first.id)) apply(base, first, event.version);
        rebase();
        break;
      }
    }
  }
  const records = [], tombstones = [];
  for (const [id, row] of view) {
    if (visible(view, id)) records.push({ id, ...row });
  }
  for (const [id, row] of base) {
    if (row.deleted) tombstones.push({ id, version: row.version });
  }
  return { records: records.sort(byId), tombstones: tombstones.sort(byId),
           pending: pending.map(({ op, sent }) => ({ op, sent })), dropped, sent };
}

console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(run)));
