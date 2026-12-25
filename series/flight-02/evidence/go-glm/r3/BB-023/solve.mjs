import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** @param {any[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map(); // id -> {version, live, parent, fields}
  /** @type {any[]} */
  let pending = []; // {op, id, kind, parent, fields, sent}
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;

  function visible(id, view) {
    const seen = new Set();
    let cur = id;
    for (;;) {
      if (seen.has(cur)) return false;
      seen.add(cur);
      const e = view.get(cur);
      if (!e || !e.live) return false;
      if (e.parent === null || e.parent === undefined) return true;
      cur = e.parent;
    }
  }

  function valid(p, view) {
    const e = view.get(p.id);
    if (p.kind === 'create') {
      if (e && e.live) return false;
      return p.parent === null || p.parent === undefined || visible(p.parent, view);
    }
    if (!e || !e.live) return false;
    return visible(p.id, view);
  }

  function applyOp(p, state) {
    if (p.kind === 'create') {
      const prev = state.get(p.id);
      state.set(p.id, {
        version: prev ? prev.version : 0, live: true,
        parent: p.parent === undefined ? null : p.parent,
        fields: { ...(p.fields || {}) },
      });
    } else if (p.kind === 'patch') {
      const e = state.get(p.id);
      for (const [k, v] of Object.entries(p.fields || {})) {
        if (v === null) delete e.fields[k];
        else e.fields[k] = v;
      }
    } else {
      const e = state.get(p.id);
      e.live = false;
    }
  }

  function cloneBase() {
    const view = new Map();
    for (const [id, e] of base) {
      view.set(id, e.live
        ? { version: e.version, live: true, parent: e.parent, fields: { ...e.fields } }
        : { version: e.version, live: false });
    }
    return view;
  }

  function viewFromBase() {
    const view = cloneBase();
    for (const p of pending) applyOp(p, view);
    return view;
  }

  function rebase() {
    const view = cloneBase();
    const kept = [];
    for (const p of pending) {
      if (valid(p, view)) {
        applyOp(p, view);
        kept.push(p);
      } else {
        dropped.push(p.op);
      }
    }
    pending = kept;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op, id: event.id, kind: event.kind,
          parent: event.parent, fields: event.fields, sent: false,
        };
        if (valid(op, viewFromBase())) pending.push(op);
        break;
      }
      case 'connect': {
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          epoch = event.epoch;
          online = true;
          for (const p of pending) p.sent = false;
        }
        break;
      }
      case 'disconnect': {
        online = false;
        for (const p of pending) p.sent = false;
        break;
      }
      case 'flush': {
        if (!online) break;
        let sentCount = pending.filter(p => p.sent).length;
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
        const cur = base.get(event.id);
        if (event.version > (cur ? cur.version : 0)) {
          if (event.deleted) base.set(event.id, { version: event.version, live: false });
          else base.set(event.id, {
            version: event.version, live: true,
            parent: event.parent === undefined ? null : event.parent,
            fields: { ...(event.fields || {}) },
          });
          rebase();
        }
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (event.epoch !== epoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        const cur = base.get(first.id);
        if (event.version > (cur ? cur.version : 0)) {
          if (first.kind === 'create') {
            base.set(first.id, {
              version: event.version, live: true,
              parent: first.parent === undefined ? null : first.parent,
              fields: { ...(first.fields || {}) },
            });
          } else if (first.kind === 'patch') {
            if (cur && cur.live) {
              for (const [k, v] of Object.entries(first.fields || {})) {
                if (v === null) delete cur.fields[k];
                else cur.fields[k] = v;
              }
            }
            if (cur) cur.version = event.version;
          } else {
            base.set(first.id, { version: event.version, live: false });
          }
        }
        rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (event.epoch !== epoch || !first || first.op !== event.op || !first.sent) break;
        pending.shift();
        dropped.push(event.op);
        rebase();
        break;
      }
    }
  }

  const view = viewFromBase();
  const records = [];
  for (const [id, e] of view) {
    if (e.live && visible(id, view)) {
      records.push({ id, parent: e.parent, fields: e.fields, version: e.version });
    }
  }
  records.sort(byId);
  const tombstones = [];
  for (const [id, e] of base) {
    if (!e.live) tombstones.push({ id, version: e.version });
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
