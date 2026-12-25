import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function isVisible(state, id) {
  const seen = new Set();
  let cur = id;
  while (cur !== null) {
    if (seen.has(cur)) return false;
    seen.add(cur);
    const e = state.get(cur);
    if (!e || !e.live) return false;
    cur = e.parent;
  }
  return true;
}

function isValid(state, op) {
  if (op.kind === 'create') {
    const e = state.get(op.id);
    if (e && e.live) return false;
    return op.parent === null || isVisible(state, op.parent);
  }
  return isVisible(state, op.id);
}

function applyEffect(state, op) {
  if (op.kind === 'create') {
    const prev = state.get(op.id);
    const version = prev ? prev.version : 0;
    state.set(op.id, {
      live: true,
      parent: op.parent,
      fields: { ...op.fields },
      version,
    });
  } else if (op.kind === 'patch') {
    const r = state.get(op.id);
    const nf = { ...r.fields };
    for (const k of Object.keys(op.fields)) {
      if (op.fields[k] === null) delete nf[k];
      else nf[k] = op.fields[k];
    }
    r.fields = nf;
  } else if (op.kind === 'delete') {
    const r = state.get(op.id);
    r.live = false;
    r.parent = null;
    r.fields = {};
  }
}

function cloneState(base) {
  const m = new Map();
  for (const [id, e] of base) {
    m.set(id, {
      live: e.live,
      parent: e.parent,
      fields: { ...e.fields },
      version: e.version,
    });
  }
  return m;
}

function run(events) {
  const base = new Map();
  let view = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let maxEpoch = 0;

  function rebase() {
    const v = cloneState(base);
    const nextPending = [];
    for (const q of pending) {
      if (isValid(v, q)) {
        applyEffect(v, q);
        nextPending.push(q);
      } else {
        dropped.push(q.op);
      }
    }
    pending = nextPending;
    return v;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const q = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.kind === 'create' ? event.parent : null,
          fields: event.fields ? { ...event.fields } : undefined,
          sent: false,
        };
        if (isValid(view, q)) {
          applyEffect(view, q);
          pending.push(q);
        }
        break;
      }
      case 'connect': {
        if (event.epoch > maxEpoch) {
          maxEpoch = event.epoch;
          currentEpoch = event.epoch;
          online = true;
          for (const q of pending) q.sent = false;
        }
        break;
      }
      case 'disconnect': {
        online = false;
        for (const q of pending) q.sent = false;
        break;
      }
      case 'flush': {
        if (!online) break;
        let sentCount = 0;
        for (const q of pending) if (q.sent) sentCount++;
        const ops = [];
        if (sentCount < event.max) {
          for (const q of pending) {
            if (sentCount >= event.max) break;
            if (!q.sent) {
              q.sent = true;
              ops.push(q.op);
              sentCount++;
            }
          }
        }
        if (ops.length) sent.push({ epoch: currentEpoch, ops });
        break;
      }
      case 'remote': {
        const b = base.get(event.id);
        const bv = b ? b.version : 0;
        if (event.version > bv) {
          if (event.deleted) {
            base.set(event.id, { live: false, parent: null, fields: {}, version: event.version });
          } else {
            base.set(event.id, {
              live: true,
              parent: event.parent,
              fields: { ...event.fields },
              version: event.version,
            });
          }
          view = rebase();
        }
        break;
      }
      case 'ack': {
        if (event.epoch !== currentEpoch) break;
        if (pending.length === 0 || pending[0].op !== event.op || !pending[0].sent) break;
        const q = pending.shift();
        const b = base.get(q.id);
        const bv = b ? b.version : 0;
        if (event.version > bv) {
          applyEffect(base, q);
          base.get(q.id).version = event.version;
        }
        view = rebase();
        break;
      }
      case 'reject': {
        if (event.epoch !== currentEpoch) break;
        if (pending.length === 0 || pending[0].op !== event.op || !pending[0].sent) break;
        const q = pending.shift();
        dropped.push(q.op);
        view = rebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, r] of view) {
    if (isVisible(view, id)) {
      const br = base.get(id);
      records.push({
        id,
        parent: r.parent,
        fields: { ...r.fields },
        version: br ? br.version : 0,
      });
    }
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, r] of base) {
    if (!r.live) tombstones.push({ id, version: r.version });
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
process.stdout.write(JSON.stringify(lists.map(run)));
