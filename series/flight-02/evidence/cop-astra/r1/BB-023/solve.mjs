import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function visible(rows, id) {
  // A longer parent chain must repeat a record.
  let remaining = rows.size;
  while (id !== null) {
    const row = rows.get(id);
    if (!row || row.deleted || remaining-- === 0) return false;
    id = row.parent;
  }
  return true;
}

function apply(rows, edit, version = rows.get(edit.id)?.version ?? 0) {
  const row = rows.get(edit.id);
  if (edit.kind === 'create') {
    if ((row && !row.deleted) || !visible(rows, edit.parent)) return false;
    rows.set(edit.id, { parent: edit.parent, fields: edit.fields, version });
  } else {
    if (!visible(rows, edit.id)) return false;
    if (edit.kind === 'delete') {
      rows.set(edit.id, { deleted: true, version });
    } else {
      const fields = { ...row.fields, ...edit.fields };
      for (const [key, value] of Object.entries(edit.fields)) {
        if (value === null) delete fields[key];
      }
      rows.set(edit.id, { parent: row.parent, fields, version });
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
        if (event.epoch <= epoch) break;
        online = true;
        epoch = event.epoch;
        for (const edit of pending) edit.sent = false;
        break;
      case 'disconnect':
        online = false;
        for (const edit of pending) edit.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        const capacity = event.max - pending.filter(edit => edit.sent).length;
        if (capacity <= 0) break;
        const batch = pending.filter(edit => !edit.sent).slice(0, capacity);
        for (const edit of batch) edit.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(edit => edit.op) });
        break;
      }
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (!online || event.epoch !== epoch || !head?.sent || event.op !== head.op) break;
        pending.shift();
        if (event.type === 'reject') dropped.push(head.op);
        else if (event.version > (base.get(head.id)?.version ?? 0)) {
          apply(base, head, event.version);
        }
        rebase();
        break;
      }
      case 'remote': {
        const { id, version, parent, fields, deleted } = event;
        if (version <= (base.get(id)?.version ?? 0)) break;
        base.set(id, deleted ? { deleted, version } : { parent, fields, version });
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
