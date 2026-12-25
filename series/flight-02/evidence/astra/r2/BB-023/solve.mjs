import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function visible(rows, id) {
  // A longer path than the number of entries must repeat a node.
  let remaining = rows.size;
  while (id !== null) {
    const row = rows.get(id);
    if (!row || row.deleted || remaining-- === 0) return false;
    id = row.parent;
  }
  return true;
}

// Entries are immutable so the view can share unchanged rows with base.
function apply(rows, edit, version = rows.get(edit.id)?.version ?? 0) {
  const { id, kind } = edit;
  const row = rows.get(id);
  if (kind === 'create') {
    if ((row && !row.deleted) || !visible(rows, edit.parent)) return false;
    rows.set(id, { parent: edit.parent, fields: edit.fields, version });
  } else {
    if (!visible(rows, id)) return false;
    if (kind === 'delete') {
      rows.set(id, { deleted: true, version });
    } else {
      const fields = { __proto__: null, ...row.fields };
      for (const [key, value] of Object.entries(edit.fields)) {
        if (value === null) delete fields[key];
        else fields[key] = value;
      }
      rows.set(id, { parent: row.parent, fields, version });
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
        // Sending and removing operations both preserve a contiguous sent prefix.
        const ops = [];
        for (let i = 0; i < Math.min(event.max, pending.length); i++) {
          if (pending[i].sent) continue;
          pending[i].sent = true;
          ops.push(pending[i].op);
        }
        if (ops.length) sent.push({ epoch, ops });
        break;
      }
      case 'remote': {
        const { id, parent, fields, version } = event;
        if (version <= (base.get(id)?.version ?? 0)) break;
        base.set(id, event.deleted ? { deleted: true, version } : { parent, fields, version });
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (!online || epoch !== event.epoch || !head?.sent || head.op !== event.op) break;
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
  typeof value === 'number' && !Number.isSafeInteger(value) && JSON.rawJSON
    ? JSON.rawJSON(context.source) : value);
console.log(JSON.stringify(lists.map(run)));
