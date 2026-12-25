import { readFileSync } from 'node:fs';

function run(events) {
  const base = new Map(), dropped = [], sent = [];
  let pending = [], view = new Map(), online = false, epoch = 0;
  function visible(rows, id) {
    const visited = new Set();
    while (id !== null) {
      if (visited.has(id)) return false;
      visited.add(id);
      const row = rows.get(id);
      if (!row || row.deleted) return false;
      id = row.parent;
    }
    return true;
  }
  function apply(rows, op, validate = true) {
    const row = rows.get(op.id);
    if (validate) {
      if (op.kind === 'create') {
        if ((row && !row.deleted) || !visible(rows, op.parent)) return false;
      } else if (!visible(rows, op.id)) return false;
    }
    const version = row?.version ?? 0;
    if (op.kind === 'create') rows.set(op.id, { parent: op.parent, fields: { ...op.fields }, version });
    else if (op.kind === 'delete') rows.set(op.id, { deleted: true, version });
    else {
      const fields = { ...row.fields };
      for (const [key, val] of Object.entries(op.fields)) {
        if (val === null) delete fields[key];
        else Object.defineProperty(fields, key, { value: val, enumerable: true, writable: true, configurable: true });
      }
      rows.set(op.id, { ...row, fields });
    }
    return true;
  }
  function rebase() {
    view = new Map(base);
    const keep = [];
    for (const op of pending) {
      if (apply(view, op)) keep.push(op);
      else dropped.push(op.op);
    }
    pending = keep;
  }
  for (const e of events) {
    if (e.type === 'local') {
      const op = { ...e, sent: false };
      if (apply(view, op)) pending.push(op);
    } else if (e.type === 'connect') {
      if (e.epoch > epoch) { epoch = e.epoch; online = true; for (const op of pending) op.sent = false; }
    } else if (e.type === 'disconnect') {
      online = false; for (const op of pending) op.sent = false;
    } else if (e.type === 'flush') {
      if (!online) continue;
      let count = pending.filter(op => op.sent).length;
      const batch = [];
      for (const op of pending) if (!op.sent && count < e.max) { op.sent = true; batch.push(op.op); count++; }
      if (batch.length) sent.push({ epoch, ops: batch });
    } else if (e.type === 'remote') {
      if (e.version <= (base.get(e.id)?.version ?? 0)) continue;
      base.set(e.id, e.deleted ? { deleted: true, version: e.version } : { parent: e.parent, fields: { ...e.fields }, version: e.version });
      rebase();
    } else if (e.type === 'ack' || e.type === 'reject') {
      if (e.epoch !== epoch || !pending.length || pending[0].op !== e.op || !pending[0].sent) continue;
      const op = pending.shift();
      if (e.type === 'reject') dropped.push(op.op);
      else if (e.version > (base.get(op.id)?.version ?? 0)) {
        apply(base, op, false);
        base.get(op.id).version = e.version;
      }
      rebase();
    }
  }
  const byId = (a,b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  const records = [...view].filter(([id]) => visible(view, id)).map(([id, row]) => ({ id, parent: row.parent, fields: row.fields, version: base.get(id)?.version ?? 0 })).sort(byId);
  const tombstones = [...base].filter(([, row]) => row.deleted).map(([id, row]) => ({ id, version: row.version })).sort(byId);
  return { records, tombstones, pending: pending.map(({op, sent}) => ({op, sent})), dropped, sent };
}
console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(run)));
