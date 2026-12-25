import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const copyFields = fields => ({ ...fields });

function live(row) {
  return row !== undefined && !row.deleted;
}

function apply(rows, op) {
  if (op.kind === 'create') {
    rows.set(op.id, {
      parent: op.parent,
      fields: copyFields(op.fields),
      version: rows.get(op.id)?.version ?? 0,
      deleted: false,
    });
    return;
  }

  const row = rows.get(op.id);
  if (op.kind === 'patch') {
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete row.fields[key];
      else row.fields[key] = value;
    }
  } else {
    rows.set(op.id, { version: row.version, deleted: true });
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

  function visible(id, rows = view) {
    const memo = new Map();
    const visiting = new Set();
    function check(current) {
      if (memo.has(current)) return memo.get(current);
      if (visiting.has(current)) return false;
      const row = rows.get(current);
      if (!live(row)) return false;
      visiting.add(current);
      const result = row.parent === null || check(row.parent);
      visiting.delete(current);
      memo.set(current, result);
      return result;
    }
    return check(id);
  }

  function rebase() {
    view = new Map();
    for (const [id, row] of base) {
      view.set(id, row.deleted
        ? { version: row.version, deleted: true }
        : { parent: row.parent, fields: copyFields(row.fields), version: row.version, deleted: false });
    }

    const survivors = [];
    for (const op of pending) {
      const row = view.get(op.id);
      const valid = op.kind === 'create'
        ? !live(row) && (op.parent === null || visible(op.parent))
        : visible(op.id);
      if (!valid) {
        dropped.push(op.op);
        continue;
      }
      apply(view, op);
      survivors.push(op);
    }
    pending = survivors;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const row = view.get(event.id);
        const valid = event.kind === 'create'
          ? !live(row) && (event.parent === null || visible(event.parent))
          : visible(event.id);
        if (!valid) break;
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          sent: false,
        };
        if (event.kind !== 'delete') {
          if (event.kind === 'create') op.parent = event.parent;
          op.fields = copyFields(event.fields);
        }
        pending.push(op);
        rebase();
        break;
      }
      case 'connect':
        if (event.epoch <= epoch) break;
        epoch = event.epoch;
        online = true;
        for (const op of pending) op.sent = false;
        break;
      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        const batch = [];
        for (const op of pending) {
          if (batch.length === event.max) break;
          if (!op.sent) {
            op.sent = true;
            batch.push(op.op);
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        const old = base.get(event.id);
        if (event.version <= (old?.version ?? 0)) break;
        base.set(event.id, event.deleted
          ? { version: event.version, deleted: true }
          : { parent: event.parent, fields: copyFields(event.fields), version: event.version, deleted: false });
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        const first = pending[0];
        if (event.epoch !== epoch || !first || !first.sent || first.op !== event.op) break;
        pending.shift();
        if (event.type === 'reject') {
          dropped.push(first.op);
          rebase();
          break;
        }

        const old = base.get(first.id);
        if (event.version > (old?.version ?? 0)) {
          if (first.kind === 'create') {
            base.set(first.id, {
              parent: first.parent,
              fields: copyFields(first.fields),
              version: event.version,
              deleted: false,
            });
          } else if (first.kind === 'delete') {
            base.set(first.id, { version: event.version, deleted: true });
          } else {
            if (live(old)) {
              const fields = copyFields(old.fields);
              for (const [key, value] of Object.entries(first.fields)) {
                if (value === null) delete fields[key];
                else fields[key] = value;
              }
              base.set(first.id, {
                parent: old.parent,
                fields,
                version: event.version,
                deleted: false,
              });
            } else {
              base.set(first.id, { version: event.version, deleted: true });
            }
          }
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, row] of view) {
    if (visible(id)) {
      records.push({ id, parent: row.parent, fields: row.fields, version: row.version });
    }
  }
  const tombstones = [];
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
