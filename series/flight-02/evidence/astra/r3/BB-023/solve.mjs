import { readFileSync } from 'node:fs';

const byId = (a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;

function visible(rows, id) {
  // Any longer path must have revisited an ancestor.
  let remaining = rows.size;
  while (id !== null) {
    const row = rows.get(id);
    if (!row || row.deleted || !remaining--) return false;
    id = row.parent;
  }
  return true;
}

function apply(rows, edit, version = rows.get(edit.id)?.version ?? 0) {
  const { id, kind, parent, fields } = edit;
  const old = rows.get(id);
  if (kind === 'create') {
    if ((old && !old.deleted) || !visible(rows, parent)) return false;
    rows.set(id, { parent, fields, version });
  } else {
    if (!visible(rows, id)) return false;
    if (kind === 'delete') {
      rows.set(id, { deleted: true, version });
    } else {
      // Rows are shared with base until replaced. Treat all keys as data.
      const next = Object.assign(Object.create(null), old.fields);
      for (const [key, value] of Object.entries(fields)) {
        if (value === null) delete next[key];
        else next[key] = value;
      }
      rows.set(id, { parent: old.parent, fields: next, version });
    }
  }
  return true;
}

function run(events) {
  const base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  function rebase() {
    view = new Map(base);
    pending = pending.filter(edit => {
      if (apply(view, edit)) return true;
      dropped.push(edit.op);
      return false;
    });
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        if (apply(view, event)) pending.push({ ...event, sent: false });
        break;
      case 'connect':
      case 'disconnect':
        if (event.type === 'connect' && event.epoch <= epoch) break;
        online = event.type === 'connect';
        if (online) epoch = event.epoch;
        for (const edit of pending) edit.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        let capacity = event.max - pending.filter(edit => edit.sent).length;
        const ops = [];
        for (const edit of pending) {
          if (capacity <= 0) break;
          if (!edit.sent) {
            edit.sent = true;
            ops.push(edit.op);
            capacity--;
          }
        }
        if (ops.length) sent.push({ epoch, ops });
        break;
      }
      case 'remote': {
        const { id, version, deleted, parent, fields } = event;
        if (version <= (base.get(id)?.version ?? 0)) break;
        base.set(id, deleted ? { deleted, version } : { parent, fields, version });
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const first = pending[0];
        if (!online || epoch !== event.epoch || !first?.sent || first.op !== event.op) break;
        pending.shift();
        if (event.type === 'reject') dropped.push(first.op);
        else if (event.version > (base.get(first.id)?.version ?? 0)) {
          apply(base, first, event.version);
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  const tombstones = [];
  for (const [id, row] of view) {
    if (visible(view, id)) records.push({ id, ...row });
  }
  for (const [id, row] of base) {
    if (row.deleted) tombstones.push({ id, version: row.version });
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
