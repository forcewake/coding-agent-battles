import { readFileSync } from 'node:fs';

function run(events) {
  const base = new Map();
  let view = new Map(), pending = [], epoch = 0, online = false;
  const dropped = [], sent = [];
  const visible = (m, id) => {
    const seen = new Set();
    while (id !== null) {
      if (seen.has(id)) return false;
      seen.add(id);
      const row = m.get(id);
      if (!row || row.deleted) return false;
      id = row.parent;
    }
    return true;
  };
  const valid = (m, op) => op.kind === 'create'
    ? (!m.has(op.id) || m.get(op.id).deleted) && (op.parent === null || visible(m, op.parent))
    : visible(m, op.id);
  const apply = (m, op, version) => {
    const old = m.get(op.id);
    const v = version ?? old?.version ?? 0;
    if (op.kind === 'create') m.set(op.id, { parent: op.parent, fields: { ...op.fields }, version: v });
    else if (op.kind === 'delete') m.set(op.id, { deleted: true, version: v });
    else {
      const fields = { ...old.fields };
      for (const [k, value] of Object.entries(op.fields)) {
        if (value === null) delete fields[k]; else Object.defineProperty(fields, k, { value, writable: true, enumerable: true, configurable: true });
      }
      m.set(op.id, { ...old, fields, version: v });
    }
  };
  const rebase = () => {
    view = new Map(base);
    const keep = [];
    for (const op of pending) {
      if (valid(view, op)) { apply(view, op); keep.push(op); }
      else dropped.push(op.op);
    }
    pending = keep;
  };
  for (const e of events) {
    if (e.type === 'local') {
      if (valid(view, e)) { const op = { ...e, sent: false }; pending.push(op); apply(view, op); }
    } else if (e.type === 'connect') {
      if (e.epoch > epoch) { epoch = e.epoch; online = true; for (const op of pending) op.sent = false; }
    } else if (e.type === 'disconnect') {
      online = false; for (const op of pending) op.sent = false;
    } else if (e.type === 'flush' && online) {
      const batch = [];
      let count = pending.filter(op => op.sent).length;
      for (const op of pending) if (!op.sent && count < e.max) { op.sent = true; count++; batch.push(op.op); }
      if (batch.length) sent.push({ epoch, ops: batch });
    } else if (e.type === 'remote') {
      if (e.version > (base.get(e.id)?.version ?? 0)) {
        base.set(e.id, e.deleted ? { deleted: true, version: e.version } : { parent: e.parent, fields: { ...e.fields }, version: e.version });
        rebase();
      }
    } else if (e.type === 'ack' || e.type === 'reject') {
      const op = pending[0];
      if (!op || !op.sent || e.epoch !== epoch || op.op !== e.op) continue;
      pending.shift();
      if (e.type === 'reject') dropped.push(op.op);
      else if (e.version > (base.get(op.id)?.version ?? 0)) apply(base, op, e.version);
      rebase();
    }
  }
  const sort = (a,b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  return {
    records: [...view].filter(([id]) => visible(view, id)).map(([id, row]) => ({ id, parent: row.parent, fields: row.fields, version: base.get(id)?.version ?? 0 })).sort(sort),
    tombstones: [...base].filter(([, row]) => row.deleted).map(([id, row]) => ({ id, version: row.version })).sort(sort),
    pending: pending.map(({ op, sent }) => ({ op, sent })), dropped, sent
  };
}
console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(run)));
