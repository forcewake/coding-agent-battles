import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function makeVisibility(view) {
  const memo = new Map();
  function vis(id) {
    if (memo.has(id)) return memo.get(id);
    const path = [];
    const onPath = new Map();
    let cur = id;
    let result;
    while (true) {
      if (memo.has(cur)) {
        result = memo.get(cur);
        break;
      }
      const entry = view.get(cur);
      if (!entry || !entry.live) {
        result = false;
        break;
      }
      if (onPath.has(cur)) {
        result = false;
        break;
      }
      onPath.set(cur, path.length);
      path.push(cur);
      if (entry.parent === null) {
        result = true;
        break;
      }
      cur = entry.parent;
    }
    for (const node of path) memo.set(node, result);
    return result;
  }
  return vis;
}

function buildView(base) {
  const view = new Map();
  for (const [id, entry] of base) {
    if (entry.live) {
      view.set(id, { live: true, parent: entry.parent, fields: { ...entry.fields } });
    } else {
      view.set(id, { live: false });
    }
  }
  return view;
}

function isValid(view, op, vis) {
  if (op.kind === 'create') {
    const existing = view.get(op.id);
    if (existing && existing.live) return false;
    if (op.parent === null) return true;
    return vis(op.parent);
  }
  return vis(op.id);
}

function applyToView(view, op) {
  if (op.kind === 'create') {
    view.set(op.id, { live: true, parent: op.parent, fields: { ...op.fields } });
  } else if (op.kind === 'patch') {
    const entry = view.get(op.id);
    if (!entry || !entry.live) return;
    for (const [key, value] of Object.entries(op.fields)) {
      if (value === null) delete entry.fields[key];
      else entry.fields[key] = value;
    }
  } else {
    view.set(op.id, { live: false });
  }
}

function applyToBase(base, op, version) {
  if (op.kind === 'create') {
    base.set(op.id, {
      live: true,
      parent: op.parent,
      fields: { ...op.fields },
      version,
    });
  } else if (op.kind === 'patch') {
    const entry = base.get(op.id);
    if (entry && entry.live) {
      for (const [key, value] of Object.entries(op.fields)) {
        if (value === null) delete entry.fields[key];
        else entry.fields[key] = value;
      }
      entry.version = version;
    } else {
      const fields = {};
      for (const [key, value] of Object.entries(op.fields)) {
        if (value !== null) fields[key] = value;
      }
      base.set(op.id, { live: true, parent: null, fields, version });
    }
  } else {
    base.set(op.id, { live: false, version });
  }
}

function run(events) {
  const base = new Map();
  let pending = [];
  let view = new Map();
  let vis = makeVisibility(view);
  const dropped = [];
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let maxAcceptedEpoch = 0;

  const baseVersion = id => {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  };

  function rebase() {
    const nextView = buildView(base);
    let nextVis = makeVisibility(nextView);
    const survivors = [];
    for (const op of pending) {
      if (isValid(nextView, op, nextVis)) {
        applyToView(nextView, op);
        if (op.kind === 'create' || op.kind === 'delete') {
          nextVis = makeVisibility(nextView);
        }
        survivors.push(op);
      } else {
        dropped.push(op.op);
      }
    }
    pending = survivors;
    view = nextView;
    vis = nextVis;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = { op: event.op, kind: event.kind, id: event.id, sent: false };
        if (event.kind === 'create') {
          op.parent = event.parent;
          op.fields = { ...(event.fields || {}) };
        } else if (event.kind === 'patch') {
          op.fields = { ...(event.fields || {}) };
        }
        if (!isValid(view, op, vis)) break;
        applyToView(view, op);
        if (op.kind === 'create' || op.kind === 'delete') {
          vis = makeVisibility(view);
        }
        pending.push(op);
        break;
      }
      case 'connect': {
        if (event.epoch <= maxAcceptedEpoch) break;
        maxAcceptedEpoch = event.epoch;
        currentEpoch = event.epoch;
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
        let sentCount = 0;
        for (const op of pending) if (op.sent) sentCount += 1;
        const batch = [];
        for (const op of pending) {
          if (sentCount >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            sentCount += 1;
            batch.push(op.op);
          }
        }
        if (batch.length) sent.push({ epoch: currentEpoch, ops: batch });
        break;
      }
      case 'reject': {
        if (event.epoch !== currentEpoch) break;
        if (pending.length === 0) break;
        const first = pending[0];
        if (first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(first.op);
        rebase();
        break;
      }
      case 'ack': {
        if (event.epoch !== currentEpoch) break;
        if (pending.length === 0) break;
        const first = pending[0];
        if (first.op !== event.op || !first.sent) break;
        pending.shift();
        if (event.version > baseVersion(first.id)) {
          applyToBase(base, first, event.version);
        }
        rebase();
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { live: false, version: event.version });
        } else {
          base.set(event.id, {
            live: true,
            parent: event.parent,
            fields: { ...(event.fields || {}) },
            version: event.version,
          });
        }
        rebase();
        break;
      }
    }
  }

  const finalVis = makeVisibility(view);
  const records = [];
  for (const [id, entry] of view) {
    if (entry.live && finalVis(id)) {
      const baseEntry = base.get(id);
      records.push({
        id,
        parent: entry.parent,
        fields: { ...entry.fields },
        version: baseEntry ? baseEntry.version : 0,
      });
    }
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, entry] of base) {
    if (!entry.live) tombstones.push({ id, version: entry.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(op => ({ op: op.op, sent: op.sent })),
    dropped: dropped.slice(),
    sent: sent.map(batch => ({ epoch: batch.epoch, ops: batch.ops.slice() })),
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
