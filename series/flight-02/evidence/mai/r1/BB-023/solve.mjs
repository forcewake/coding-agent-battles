import { readFileSync } from 'node:fs';

const byId = (left, right) =>
  left.id < right.id ? -1 : left.id > right.id ? 1 : 0;

function cloneEntry(entry) {
  if (entry.deleted) return { deleted: true, version: entry.version };
  return {
    parent: entry.parent,
    fields: { ...entry.fields },
    version: entry.version,
  };
}

function cloneState(state) {
  return new Map([...state].map(([id, entry]) => [id, cloneEntry(entry)]));
}

function isVisible(state, id) {
  const visited = new Set();
  let current = id;
  while (true) {
    if (visited.has(current)) return false;
    visited.add(current);
    const entry = state.get(current);
    if (!entry || entry.deleted) return false;
    if (entry.parent === null) return true;
    current = entry.parent;
  }
}

function applyOp(state, operation) {
  const entry = state.get(operation.id);
  if (operation.kind === 'create') {
    if ((entry && !entry.deleted) ||
        (operation.parent !== null && !isVisible(state, operation.parent))) {
      return false;
    }
    state.set(operation.id, {
      parent: operation.parent,
      fields: { ...operation.fields },
      version: entry?.version ?? 0,
    });
    return true;
  }

  if (!isVisible(state, operation.id)) return false;
  if (operation.kind === 'patch') {
    const next = state.get(operation.id);
    for (const [key, value] of Object.entries(operation.fields)) {
      if (value === null) delete next.fields[key];
      else next.fields[key] = value;
    }
  } else {
    state.set(operation.id, { deleted: true, version: entry.version });
  }
  return true;
}

function run(events) {
  let base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let acceptedEpoch = 0;

  function rebase() {
    const nextView = cloneState(base);
    const survivors = [];
    for (const operation of pending) {
      if (applyOp(nextView, operation)) survivors.push(operation);
      else dropped.push(operation.op);
    }
    pending = survivors;
    view = nextView;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const operation = { ...event, sent: false };
        if (applyOp(view, operation)) pending.push(operation);
        break;
      }
      case 'connect':
        if (event.epoch <= acceptedEpoch) break;
        acceptedEpoch = event.epoch;
        epoch = event.epoch;
        online = true;
        for (const operation of pending) operation.sent = false;
        break;
      case 'disconnect':
        online = false;
        for (const operation of pending) operation.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        const sentCount = pending.reduce(
          (count, operation) => count + Number(operation.sent), 0);
        const batch = pending.filter(operation => !operation.sent)
          .slice(0, Math.max(0, event.max - sentCount));
        for (const operation of batch) operation.sent = true;
        if (batch.length) sent.push({ epoch, ops: batch.map(operation => operation.op) });
        break;
      }
      case 'remote': {
        const current = base.get(event.id);
        if (event.version <= (current?.version ?? 0)) break;
        if (event.deleted) {
          base.set(event.id, { deleted: true, version: event.version });
        } else {
          base.set(event.id, {
            parent: event.parent,
            fields: { ...event.fields },
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        const operation = pending[0];
        if (event.epoch !== epoch || !operation?.sent || operation.op !== event.op) break;
        pending.shift();
        const current = base.get(operation.id);
        if (event.version > (current?.version ?? 0)) {
          applyOp(base, operation);
          base.get(operation.id).version = event.version;
        }
        rebase();
        break;
      }
      case 'reject': {
        const operation = pending[0];
        if (event.epoch !== epoch || !operation?.sent || operation.op !== event.op) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  const tombstones = [];
  for (const [id, entry] of view) {
    if (entry.deleted) continue;
    if (isVisible(view, id)) {
      records.push({
        id,
        parent: entry.parent,
        fields: { ...entry.fields },
        version: entry.version,
      });
    }
  }
  for (const [id, entry] of base) {
    if (entry.deleted) tombstones.push({ id, version: entry.version });
  }

  records.sort(byId);
  tombstones.sort(byId);
  return {
    records,
    tombstones,
    pending: pending.map(({ op, sent: isSent }) => ({ op, sent: isSent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
