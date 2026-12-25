import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function visible(rows, id) {
  // A path longer than the entire map must have repeated an id.
  let left = rows.size;
  while (id !== null) {
    const row = rows.get(id);
    if (!row || row.deleted || left-- === 0) return false;
    id = row.parent;
  }
  return true;
}

function valid(rows, edit) {
  if (edit.kind !== 'create') return visible(rows, edit.id);
  const old = rows.get(edit.id);
  return (!old || old.deleted) && visible(rows, edit.parent);
}

// Rows are replaced, so the view can safely share untouched rows with base.
function apply(rows, edit, version = rows.get(edit.id)?.version ?? 0) {
  const { kind, id } = edit;
  if (kind === 'delete') {
    rows.set(id, { deleted: true, version });
  } else if (kind === 'create') {
    rows.set(id, { parent: edit.parent, fields: edit.fields, version });
  } else {
    const old = rows.get(id);
    const fields = Object.assign(Object.create(null), old.fields);
    for (const [key, value] of Object.entries(edit.fields)) {
      if (value === null) delete fields[key];
      else fields[key] = value;
    }
    rows.set(id, { parent: old.parent, fields, version });
  }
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
      if (!valid(view, edit)) {
        dropped.push(edit.op);
        return false;
      }
      apply(view, edit);
      return true;
    });
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        if (valid(view, event)) {
          apply(view, event);
          pending.push({ ...event, sent: false });
        }
        break;
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        for (const edit of pending) edit.sent = false;
        break;
      case 'disconnect':
        online = false;
        for (const edit of pending) edit.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        let capacity = event.max - pending.filter(edit => edit.sent).length;
        const ops = [];
        for (const edit of pending) {
          if (capacity <= 0) break;
          if (edit.sent) continue;
          edit.sent = true;
          ops.push(edit.op);
          capacity--;
        }
        if (ops.length) sent.push({ epoch, ops });
        break;
      }
      case 'remote': {
        const { id, version, parent, fields, deleted } = event;
        if (version <= (base.get(id)?.version ?? 0)) break;
        base.set(id, deleted ? { deleted, version } : { parent, fields, version });
        rebase();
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

const lists = JSON.parse(readFileSync(0, 'utf8'), (key, value, context) =>
  typeof value === 'number' && !Number.isSafeInteger(value) && context?.source && JSON.rawJSON
    ? JSON.rawJSON(context.source) : value);
console.log(JSON.stringify(lists.map(run)));
