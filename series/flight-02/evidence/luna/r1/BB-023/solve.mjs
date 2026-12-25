import { readFileSync } from 'node:fs';

const clone = map => new Map([...map].map(([id, row]) => [id, row.deleted
  ? { deleted: true, version: row.version }
  : { parent: row.parent, fields: { ...row.fields }, version: row.version }]));
function visible(map, id, memo = new Map(), path = new Set()) {
  if (memo.has(id)) return memo.get(id);
  const row = map.get(id);
  if (!row || row.deleted || path.has(id)) return false;
  if (row.parent === null) return true;
  path.add(id);
  const result = visible(map, row.parent, memo, path);
  path.delete(id);
  memo.set(id, result);
  return result;
}
function apply(map, event, version = undefined) {
  const current = map.get(event.id);
  if (event.kind === 'create') {
    if (current && !current.deleted) return false;
    if (event.parent !== null && !visible(map, event.parent)) return false;
    map.set(event.id, { parent: event.parent, fields: { ...event.fields }, version: version ?? 0 });
    return true;
  }
  if (!visible(map, event.id)) return false;
  const v = version ?? current.version;
  if (event.kind === 'patch') {
    const fields = { ...current.fields };
    for (const [key, value] of Object.entries(event.fields)) {
      if (value === null) delete fields[key]; else fields[key] = value;
    }
    map.set(event.id, { ...current, fields, version: v });
  } else map.set(event.id, { deleted: true, version: v });
  return true;
}
function rebase(base, pending, dropped) {
  const view = clone(base), kept = [];
  for (const item of pending) {
    if (apply(view, item.event)) kept.push(item); else dropped.push(item.op);
  }
  return { view, pending: kept };
}
function run(events) {
  const base = new Map();
  let pending = [], view = clone(base), online = false, epoch = 0, highestEpoch = 0;
  const dropped = [], sent = [];
  for (const event of events) {
    if (event.type === 'local') {
      if (apply(view, event)) pending.push({ op: event.op, id: event.id, sent: false, event: { ...event } });
    } else if (event.type === 'connect') {
      if (event.epoch > highestEpoch) {
        highestEpoch = epoch = event.epoch; online = true;
        for (const item of pending) item.sent = false;
      }
    } else if (event.type === 'disconnect') {
      online = false;
      for (const item of pending) item.sent = false;
    } else if (event.type === 'flush') {
      if (online) {
        const batch = pending.filter(item => !item.sent).slice(0, event.max);
        for (const item of batch) item.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(item => item.op) });
      }
    } else if (event.type === 'remote') {
      const old = base.get(event.id);
      if (event.version > (old?.version || 0)) {
        if (event.deleted) base.set(event.id, { deleted: true, version: event.version });
        else base.set(event.id, { parent: event.parent, fields: { ...event.fields }, version: event.version });
        const result = rebase(base, pending, dropped); pending = result.pending; view = result.view;
      }
    } else if ((event.type === 'ack' || event.type === 'reject') && event.epoch === epoch &&
               pending[0]?.op === event.op && pending[0].sent) {
      const item = pending.shift();
      if (event.type === 'reject') dropped.push(item.op);
      else if (event.version > (base.get(item.id)?.version || 0)) {
        const opEvent = item.event;
        if (opEvent.kind === 'delete') base.set(item.id, { deleted: true, version: event.version });
        else apply(base, opEvent, event.version);
        const row = base.get(item.id);
        if (row) row.version = event.version;
      }
      const result = rebase(base, pending, dropped); pending = result.pending; view = result.view;
    }
  }
  const records = [];
  for (const [id, row] of view) if (visible(view, id))
    records.push({ id, parent: row.parent, fields: row.fields, version: row.version });
  records.sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const tombstones = [...base].filter(([, row]) => row.deleted)
    .map(([id, row]) => ({ id, version: row.version }))
    .sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  return { records, tombstones, pending: pending.map(({ op, sent }) => ({ op, sent })), dropped, sent };
}
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
