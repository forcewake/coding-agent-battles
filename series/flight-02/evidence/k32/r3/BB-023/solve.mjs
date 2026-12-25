import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function cloneBase(base) {
  const m = new Map();
  for (const [id, r] of base) {
    if (r.deleted) m.set(id, { deleted: true });
    else m.set(id, { deleted: false, parent: r.parent, fields: { ...r.fields } });
  }
  return m;
}

function visibleMap(state) {
  const memo = new Map();
  const visiting = new Set();
  function vis(id) {
    if (id === null) return true;
    if (memo.has(id)) return memo.get(id);
    if (visiting.has(id)) return false;
    const r = state.get(id);
    if (!r || r.deleted) {
      memo.set(id, false);
      return false;
    }
    visiting.add(id);
    const res = vis(r.parent);
    visiting.delete(id);
    memo.set(id, res);
    return res;
  }
  for (const [id, r] of state) {
    if (!r.deleted) vis(id);
  }
  return memo;
}

function isValid(state, op) {
  if (op.kind === 'create') {
    const existing = state.get(op.id);
    if (existing && !existing.deleted) return false;
    if (op.parent === null) return true;
    return visibleMap(state).get(op.parent) === true;
  }
  return visibleMap(state).get(op.id) === true;
}

function applyFields(fields, patch) {
  const next = { ...fields };
  for (const k of Object.keys(patch)) {
    if (patch[k] === null) delete next[k];
    else next[k] = patch[k];
  }
  return next;
}

function applyToState(state, op) {
  if (op.kind === 'create') {
    state.set(op.id, { deleted: false, parent: op.parent, fields: { ...op.fields } });
  } else if (op.kind === 'patch') {
    const r = state.get(op.id);
    r.fields = applyFields(r.fields, op.fields);
  } else if (op.kind === 'delete') {
    state.set(op.id, { deleted: true });
  }
}

/** @param {any[]} events */
function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  const baseVersion = id => (base.has(id) ? base.get(id).version : 0);

  function rebase() {
    const work = cloneBase(base);
    const survivors = [];
    for (const q of pending) {
      if (isValid(work, q)) {
        applyToState(work, q);
        survivors.push(q);
      } else {
        dropped.push(q.op);
      }
    }
    pending = survivors;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = cloneBase(base);
        for (const q of pending) applyToState(view, q);
        if (isValid(view, event)) {
          pending.push({
            op: event.op,
            kind: event.kind,
            id: event.id,
            parent: event.kind === 'create' ? event.parent : undefined,
            fields: event.kind === 'patch' || event.kind === 'create' ? { ...event.fields } : undefined,
            sent: false,
          });
        }
        break;
      }
      case 'connect':
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          epoch = event.epoch;
          online = true;
          for (const p of pending) p.sent = false;
        }
        break;
      case 'disconnect':
        online = false;
        for (const p of pending) p.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        let sentCount = 0;
        for (const p of pending) if (p.sent) sentCount++;
        const marked = [];
        for (const p of pending) {
          if (sentCount >= event.max) break;
          if (!p.sent) {
            p.sent = true;
            sentCount++;
            marked.push(p.op);
          }
        }
        if (marked.length) sent.push({ epoch, ops: marked });
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { deleted: true, version: event.version });
        } else {
          base.set(event.id, {
            deleted: false,
            parent: event.parent,
            fields: { ...event.fields },
            version: event.version,
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (event.epoch !== epoch || !pending.length || pending[0].op !== event.op || !pending[0].sent) break;
        const done = pending.shift();
        if (event.version > baseVersion(done.id)) {
          if (done.kind === 'create') {
            base.set(done.id, { deleted: false, parent: done.parent, fields: { ...done.fields }, version: event.version });
          } else if (done.kind === 'patch') {
            const r = base.get(done.id);
            r.fields = applyFields(r.fields, done.fields);
            r.version = event.version;
          } else {
            base.set(done.id, { deleted: true, version: event.version });
          }
        }
        rebase();
        break;
      }
      case 'reject': {
        if (event.epoch !== epoch || !pending.length || pending[0].op !== event.op || !pending[0].sent) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const view = cloneBase(base);
  for (const q of pending) applyToState(view, q);
  const vis = visibleMap(view);
  const records = [];
  for (const [id, r] of view) {
    if (!r.deleted && vis.get(id) === true) {
      records.push({ id, parent: r.parent, fields: { ...r.fields }, version: baseVersion(id) });
    }
  }
  records.sort(byId);
  const tombstones = [];
  for (const [id, r] of base) {
    if (r.deleted) tombstones.push({ id, version: r.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map(p => ({ op: p.op, sent: p.sent })),
    dropped,
    sent,
  };
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
