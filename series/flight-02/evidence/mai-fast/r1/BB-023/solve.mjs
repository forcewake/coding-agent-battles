import { readFileSync } from 'node:fs';

function cloneFields(fields) {
  return fields == null ? {} : { ...fields };
}

function cloneBase(base) {
  const copy = new Map();
  for (const [id, entry] of base) {
    if (entry.live) {
      copy.set(id, {
        live: true,
        parent: entry.parent,
        fields: cloneFields(entry.fields),
        version: entry.version,
      });
    } else {
      copy.set(id, { live: false, version: entry.version });
    }
  }
  return copy;
}

function clonePending(pending) {
  return pending.map(op => ({
    op: op.op,
    kind: op.kind,
    id: op.id,
    parent: op.parent,
    fields: op.fields == null ? undefined : { ...op.fields },
    sent: op.sent,
  }));
}

function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let greatestAcceptedEpoch = 0;

  function isVisible(view, id) {
    const memo = new Map();
    const active = new Set();

    function visible(recordId) {
      if (memo.has(recordId)) return memo.get(recordId);
      if (active.has(recordId)) {
        return false;
      }

      const entry = view.get(recordId);
      if (!entry || !entry.live) {
        memo.set(recordId, false);
        return false;
      }

      active.add(recordId);
      let result;
      if (entry.parent === null) {
        result = true;
      } else {
        result = visible(entry.parent);
      }
      active.delete(recordId);
      memo.set(recordId, result);
      return result;
    }

    return visible(id);
  }

  function validViewOp(view, op) {
    if (op.kind === 'create') {
      const existing = view.get(op.id);
      if (existing && existing.live) return false;
      if (op.parent === null) return true;
      return op.parent != null && isVisible(view, op.parent);
    }

    if (op.kind === 'patch') {
      return isVisible(view, op.id);
    }

    if (op.kind === 'delete') {
      return isVisible(view, op.id);
    }

    return false;
  }

  function rebase() {
    const view = cloneBase(base);
    const survivors = [];

    for (const op of pending) {
      if (!validViewOp(view, op)) {
        dropped.push(op.op);
        continue;
      }

      survivors.push(op);

      if (op.kind === 'create') {
        const old = view.get(op.id);
        view.set(op.id, {
          live: true,
          parent: op.parent,
          fields: cloneFields(op.fields),
          version: old == null ? 0 : old.version,
        });
      } else if (op.kind === 'patch') {
        const entry = view.get(op.id);
        if (entry && entry.live) {
          const fields = cloneFields(entry.fields);
          for (const [key, value] of Object.entries(op.fields || {})) {
            if (value === null) delete fields[key];
            else fields[key] = value;
          }
          entry.fields = fields;
        }
      } else if (op.kind === 'delete') {
        const entry = view.get(op.id);
        view.set(op.id, {
          live: false,
          version: entry == null ? 0 : entry.version,
        });
      }
    }

    pending = clonePending(survivors);
    return view;
  }

  function baseVersion(id) {
    const entry = base.get(id);
    return entry == null ? 0 : entry.version;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = rebase();
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.kind === 'create' ? event.parent : undefined,
          fields: event.kind === 'create'
            ? cloneFields(event.fields)
            : (event.kind === 'patch' ? cloneFields(event.fields) : undefined),
          sent: false,
        };
        if (!validViewOp(view, op)) break;
        pending.push(op);
        rebase();
        break;
      }

      case 'connect': {
        if (event.epoch <= greatestAcceptedEpoch) break;
        greatestAcceptedEpoch = event.epoch;
        epoch = event.epoch;
        online = true;
        for (const op of pending) op.sent = false;
        break;
      }

      case 'disconnect': {
        online = false;
        for (const op of pending) op.sent = false;
        break;
      }

      case 'flush': {
        if (!online) break;
        const batch = [];
        for (const op of pending) {
          if (!op.sent) {
            op.sent = true;
            batch.push(op.op);
            if (batch.length === event.max) break;
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }

      case 'remote': {
        const current = base.get(event.id);
        if (current && event.version <= current.version) break;
        if (event.deleted) {
          base.set(event.id, { live: false, version: event.version });
        } else {
          base.set(event.id, {
            live: true,
            parent: event.parent,
            fields: cloneFields(event.fields),
            version: event.version,
          });
        }
        rebase();
        break;
      }

      case 'ack': {
        if (event.epoch !== epoch || pending.length === 0) break;
        const first = pending[0];
        if (first.op !== event.op || !first.sent) break;

        pending = pending.slice(1);
        const id = first.id;
        if (event.version > baseVersion(id)) {
          if (first.kind === 'create') {
            base.set(id, {
              live: true,
              parent: first.parent,
              fields: cloneFields(first.fields),
              version: event.version,
            });
          } else if (first.kind === 'patch') {
            const entry = base.get(id);
            if (entry && entry.live) {
              const fields = cloneFields(entry.fields);
              for (const [key, value] of Object.entries(first.fields || {})) {
                if (value === null) delete fields[key];
                else fields[key] = value;
              }
              entry.fields = fields;
              entry.version = event.version;
            }
          } else if (first.kind === 'delete') {
            base.set(id, { live: false, version: event.version });
          }
        }
        rebase();
        break;
      }

      case 'reject': {
        if (event.epoch !== epoch || pending.length === 0) break;
        const first = pending[0];
        if (first.op !== event.op || !first.sent) break;

        pending = pending.slice(1);
        dropped.push(first.op);
        rebase();
        break;
      }
    }
  }

  const view = rebase();

  const records = [];
  for (const [id, entry] of view) {
    if (entry.live && isVisible(view, id)) {
      records.push({
        id,
        parent: entry.parent,
        fields: cloneFields(entry.fields),
        version: baseVersion(id),
      });
    }
  }
  records.sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

  const tombstones = [];
  for (const [id, entry] of base) {
    if (!entry.live) tombstones.push({ id, version: entry.version });
  }
  tombstones.sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

  return {
    records,
    tombstones,
    pending: pending.map(op => ({ op: op.op, sent: op.sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
