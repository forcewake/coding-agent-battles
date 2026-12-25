import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function visible(rows, id) {
  // A longer path than the live map must have revisited a parent.
  let remaining = rows.size;
  while (id !== null) {
    const row = rows.get(id);
    if (!row || remaining-- === 0) return false;
    id = row.parent;
  }
  return true;
}

function valid(rows, edit) {
  return edit.kind === 'create'
    ? !rows.has(edit.id) && visible(rows, edit.parent)
    : visible(rows, edit.id);
}

function apply(rows, edit) {
  const { id, kind } = edit;
  if (kind === 'delete') {
    rows.delete(id);
  } else if (kind === 'create') {
    rows.set(id, { parent: edit.parent, fields: edit.fields });
  } else {
    const row = rows.get(id);
    const fields = { ...row.fields, ...edit.fields };
    for (const [key, value] of Object.entries(edit.fields)) {
      if (value === null) delete fields[key];
    }
    rows.set(id, { parent: row.parent, fields });
  }
}

function run(events) {
  // Versions survive deletion; only live records occupy the row maps.
  const versions = new Map();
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
        const { id, version, parent, fields } = event;
        if (version <= (versions.get(id) ?? 0)) break;
        versions.set(id, version);
        if (event.deleted) base.delete(id);
        else base.set(id, { parent, fields });
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const head = pending[0];
        if (!online || event.epoch !== epoch || !head?.sent || head.op !== event.op) break;
        pending.shift();
        if (event.type === 'reject') {
          dropped.push(head.op);
        } else if (event.version > (versions.get(head.id) ?? 0)) {
          apply(base, head);
          versions.set(head.id, event.version);
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  const tombstones = [];
  for (const [id, row] of view) {
    if (visible(view, id)) records.push({ id, ...row, version: versions.get(id) ?? 0 });
  }
  for (const [id, version] of versions) {
    if (!base.has(id)) tombstones.push({ id, version });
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
