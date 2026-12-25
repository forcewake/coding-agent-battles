import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function cloneFields(src) {
  const out = Object.create(null);
  if (src) {
    for (const [k, v] of Object.entries(src)) {
      out[k] = v;
    }
  }
  return out;
}

function isVisible(state, id) {
  const seen = new Set();
  let cur = id;
  while (cur !== null) {
    if (seen.has(cur)) return false;
    seen.add(cur);
    const entry = state.get(cur);
    if (!entry || !entry.live) return false;
    cur = entry.parent;
  }
  return true;
}

function isOpValid(state, op) {
  if (op.kind === 'create') {
    const existing = state.get(op.id);
    if (existing && existing.live) return false;
    return op.parent === null || isVisible(state, op.parent);
  }
  return isVisible(state, op.id);
}

function applyOp(state, op, newVersion = null) {
  const prevVersion = state.get(op.id)?.version ?? 0;
  const version = newVersion !== null ? newVersion : prevVersion;

  if (op.kind === 'create') {
    state.set(op.id, {
      live: true,
      version,
      parent: op.parent,
      fields: cloneFields(op.fields),
    });
  } else if (op.kind === 'patch') {
    const entry = state.get(op.id);
    const nextFields = cloneFields(entry.fields);
    for (const [k, v] of Object.entries(op.fields)) {
      if (v === null) {
        delete nextFields[k];
      } else {
        nextFields[k] = v;
      }
    }
    state.set(op.id, {
      live: true,
      version,
      parent: entry.parent,
      fields: nextFields,
    });
  } else if (op.kind === 'delete') {
    state.set(op.id, {
      live: false,
      version,
    });
  }
}

function cloneState(base) {
  const copy = new Map();
  for (const [id, entry] of base.entries()) {
    if (entry.live) {
      copy.set(id, {
        live: true,
        version: entry.version,
        parent: entry.parent,
        fields: cloneFields(entry.fields),
      });
    } else {
      copy.set(id, {
        live: false,
        version: entry.version,
      });
    }
  }
  return copy;
}

function run(events) {
  const base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];

  let online = false;
  let currentEpoch = 0;
  let maxAcceptedEpoch = 0;

  function rebase() {
    view = cloneState(base);
    const nextPending = [];
    for (const item of pending) {
      if (isOpValid(view, item)) {
        applyOp(view, item);
        nextPending.push(item);
      } else {
        dropped.push(item.op);
      }
    }
    pending = nextPending;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const opItem = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.kind === 'create' ? event.parent : null,
          fields: event.fields ? cloneFields(event.fields) : undefined,
          sent: false,
        };
        if (isOpValid(view, opItem)) {
          applyOp(view, opItem);
          pending.push(opItem);
        }
        break;
      }

      case 'connect': {
        if (event.epoch > maxAcceptedEpoch) {
          maxAcceptedEpoch = event.epoch;
          currentEpoch = event.epoch;
          online = true;
          for (const item of pending) {
            item.sent = false;
          }
        }
        break;
      }

      case 'disconnect': {
        online = false;
        for (const item of pending) {
          item.sent = false;
        }
        break;
      }

      case 'flush': {
        if (!online) break;
        let sentCount = 0;
        for (const item of pending) {
          if (item.sent) sentCount++;
        }
        const newlySent = [];
        for (const item of pending) {
          if (sentCount >= event.max) break;
          if (!item.sent) {
            item.sent = true;
            sentCount++;
            newlySent.push(item.op);
          }
        }
        if (newlySent.length > 0) {
          sent.push({ epoch: currentEpoch, ops: newlySent });
        }
        break;
      }

      case 'remote': {
        const baseVer = base.get(event.id)?.version ?? 0;
        if (event.version <= baseVer) break;
        if (event.deleted) {
          base.set(event.id, {
            live: false,
            version: event.version,
          });
        } else {
          base.set(event.id, {
            live: true,
            version: event.version,
            parent: event.parent,
            fields: cloneFields(event.fields),
          });
        }
        rebase();
        break;
      }

      case 'ack': {
        if (
          !online ||
          event.epoch !== currentEpoch ||
          pending.length === 0 ||
          pending[0].op !== event.op ||
          !pending[0].sent
        ) {
          break;
        }
        const done = pending.shift();
        const baseVer = base.get(done.id)?.version ?? 0;
        if (event.version > baseVer) {
          applyOp(base, done, event.version);
        }
        rebase();
        break;
      }

      case 'reject': {
        if (
          !online ||
          event.epoch !== currentEpoch ||
          pending.length === 0 ||
          pending[0].op !== event.op ||
          !pending[0].sent
        ) {
          break;
        }
        const bad = pending.shift();
        dropped.push(bad.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view.entries()) {
    if (entry.live && isVisible(view, id)) {
      records.push({
        id,
        parent: entry.parent,
        fields: entry.fields,
        version: base.get(id)?.version ?? 0,
      });
    }
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, entry] of base.entries()) {
    if (!entry.live) {
      tombstones.push({
        id,
        version: entry.version,
      });
    }
  }
  tombstones.sort(byId);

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
