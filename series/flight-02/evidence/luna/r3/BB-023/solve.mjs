import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const cloneFields = fields => ({ ...fields });

function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;

  function visible(rows, id, visiting = new Set()) {
    const row = rows.get(id);
    if (!row || row.deleted || visiting.has(id)) return false;
    if (row.parent === null) return true;
    visiting.add(id);
    const result = visible(rows, row.parent, visiting);
    visiting.delete(id);
    return result;
  }

  function apply(rows, op) {
    const row = rows.get(op.id);
    if (op.kind === 'create') {
      if ((row && !row.deleted) || (op.parent !== null && !visible(rows, op.parent))) return false;
      rows.set(op.id, { parent: op.parent, fields: cloneFields(op.fields), version: row?.version ?? 0 });
      return true;
    }
    if (!visible(rows, op.id)) return false;
    if (op.kind === 'patch') {
      const fields = cloneFields(row.fields);
      for (const [key, value] of Object.entries(op.fields)) {
        if (value === null) delete fields[key];
        else fields[key] = value;
      }
      rows.set(op.id, { ...row, fields });
    } else {
      rows.set(op.id, { deleted: true, version: row.version });
    }
    return true;
  }

  function rebase() {
    const view = new Map([...base].map(([id, row]) => [id, row.deleted ? { ...row } : { ...row, fields: cloneFields(row.fields) }]));
    const kept = [];
    for (const op of pending) {
      if (apply(view, op)) kept.push(op);
      else dropped.push(op.op);
    }
    pending = kept;
    return view;
  }

  let view = new Map();
  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = { ...event, fields: event.fields ? cloneFields(event.fields) : undefined };
        if (apply(view, op)) pending.push({ ...op, sent: false });
        break;
      }
      case 'connect':
        if (event.epoch > epoch) {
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
        const countSent = pending.reduce((n, op) => n + (op.sent ? 1 : 0), 0);
        const slots = Math.max(0, event.max - countSent);
        const batch = pending.filter(op => !op.sent).slice(0, slots);
        for (const op of batch) op.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(op => op.op) });
        break;
      }
      case 'remote': {
        const previous = base.get(event.id);
        if (event.version <= (previous?.version ?? 0)) break;
        base.set(event.id, event.deleted
          ? { deleted: true, version: event.version }
          : { parent: event.parent, fields: cloneFields(event.fields), version: event.version });
        view = rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (event.epoch !== epoch || !head || head.op !== event.op || !head.sent) break;
        pending.shift();
        if (event.type === 'reject') {
          dropped.push(head.op);
        } else {
          const previous = base.get(head.id);
          if (event.version > (previous?.version ?? 0)) {
            if (head.kind === 'create') base.set(head.id, { parent: head.parent, fields: cloneFields(head.fields), version: event.version });
            else if (head.kind === 'patch') {
              const fields = cloneFields(previous && !previous.deleted ? previous.fields : {});
              for (const [key, value] of Object.entries(head.fields)) {
                if (value === null) delete fields[key];
                else fields[key] = value;
              }
              if (previous && !previous.deleted) base.set(head.id, { ...previous, fields, version: event.version });
              else base.set(head.id, { deleted: true, version: event.version });
            } else base.set(head.id, { deleted: true, version: event.version });
          }
        }
        view = rebase();
        break;
      }
    }
  }

  const records = [...view].filter(([id, row]) => !row.deleted && visible(view, id))
    .map(([id, row]) => ({ id, parent: row.parent, fields: row.fields, version: base.get(id)?.version ?? 0 })).sort(byId);
  const tombstones = [...base].filter(([, row]) => row.deleted)
    .map(([id, row]) => ({ id, version: row.version })).sort(byId);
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
