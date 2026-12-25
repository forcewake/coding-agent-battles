import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

class View {
  constructor(base) {
    this.entries = new Map();
    this.children = new Map();
    this.visible = new Map();
    for (const [id, b] of base) {
      if (b.deleted) {
        this.entries.set(id, { live: false });
      } else {
        this.entries.set(id, { live: true, parent: b.parent, fields: { ...b.fields } });
      }
    }
    for (const [id, e] of this.entries) {
      if (e.live && e.parent !== null) this.addChild(e.parent, id);
    }
    this.computeVisibility();
  }

  addChild(parent, id) {
    let set = this.children.get(parent);
    if (!set) {
      set = new Set();
      this.children.set(parent, set);
    }
    set.add(id);
  }

  removeChild(parent, id) {
    const set = this.children.get(parent);
    if (set) {
      set.delete(id);
      if (set.size === 0) this.children.delete(parent);
    }
  }

  computeVisibility() {
    const entries = this.entries;
    const vis = new Map();
    this.visible = vis;
    for (const [startId, startEntry] of entries) {
      if (!startEntry.live || vis.has(startId)) continue;
      const path = [];
      const inPath = new Set();
      let x = startId;
      let result = false;
      while (true) {
        const e = entries.get(x);
        if (!e || !e.live) {
          result = false;
          break;
        }
        if (vis.has(x)) {
          result = vis.get(x);
          break;
        }
        if (inPath.has(x)) {
          result = false;
          break;
        }
        inPath.add(x);
        path.push(x);
        const p = e.parent;
        if (p === null) {
          result = true;
          break;
        }
        x = p;
      }
      for (const node of path) vis.set(node, result);
    }
  }

  isLive(id) {
    const e = this.entries.get(id);
    return !!(e && e.live);
  }

  isVisible(id) {
    const e = this.entries.get(id);
    return !!(e && e.live && this.visible.get(id) === true);
  }

  createOp(id, parent, fields) {
    this.entries.set(id, { live: true, parent, fields: { ...fields } });
    if (parent !== null) this.addChild(parent, id);
    this.visible.set(id, true);
    const stack = [id];
    while (stack.length) {
      const p = stack.pop();
      const kids = this.children.get(p);
      if (!kids) continue;
      for (const c of kids) {
        const ce = this.entries.get(c);
        if (!ce || !ce.live) continue;
        if (this.visible.get(c) !== true) {
          this.visible.set(c, true);
          stack.push(c);
        }
      }
    }
  }

  patchOp(id, fields) {
    const e = this.entries.get(id);
    if (!e || !e.live) return;
    for (const [k, v] of Object.entries(fields)) {
      if (v === null) delete e.fields[k];
      else e.fields[k] = v;
    }
  }

  deleteOp(id) {
    const e = this.entries.get(id);
    if (!e || !e.live) return;
    if (e.parent !== null) this.removeChild(e.parent, id);
    this.entries.set(id, { live: false });
    this.visible.set(id, false);
    const stack = [id];
    const seen = new Set([id]);
    while (stack.length) {
      const p = stack.pop();
      const kids = this.children.get(p);
      if (!kids) continue;
      for (const c of kids) {
        const ce = this.entries.get(c);
        if (!ce || !ce.live) continue;
        this.visible.set(c, false);
        if (!seen.has(c)) {
          seen.add(c);
          stack.push(c);
        }
      }
    }
  }
}

/** @param {any[]} events */
function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let currentEpoch = 0;
  let view = new View(base);

  function applyToBase(op, version) {
    if (op.kind === 'create') {
      base.set(op.id, {
        version,
        deleted: false,
        parent: op.parent,
        fields: { ...(op.fields || {}) },
      });
    } else if (op.kind === 'patch') {
      const old = base.get(op.id);
      const liveOld = old && !old.deleted;
      const fields = liveOld ? { ...old.fields } : {};
      for (const [k, v] of Object.entries(op.fields || {})) {
        if (v === null) delete fields[k];
        else fields[k] = v;
      }
      base.set(op.id, {
        version,
        deleted: false,
        parent: liveOld ? old.parent : null,
        fields,
      });
    } else {
      base.set(op.id, { version, deleted: true });
    }
  }

  function rebase() {
    view = new View(base);
    const kept = [];
    for (const op of pending) {
      let valid = false;
      if (op.kind === 'create') {
        valid = !view.isLive(op.id) && (op.parent === null || view.isVisible(op.parent));
      } else {
        valid = view.isVisible(op.id);
      }
      if (!valid) {
        dropped.push(op.op);
        continue;
      }
      if (op.kind === 'create') view.createOp(op.id, op.parent, op.fields);
      else if (op.kind === 'patch') view.patchOp(op.id, op.fields);
      else view.deleteOp(op.id);
      kept.push(op);
    }
    pending = kept;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const id = event.id;
        let valid = false;
        if (event.kind === 'create') {
          const parent = event.parent === undefined ? null : event.parent;
          valid = !view.isLive(id) && (parent === null || view.isVisible(parent));
        } else if (event.kind === 'patch' || event.kind === 'delete') {
          valid = view.isVisible(id);
        }
        if (!valid) break;
        const op = { op: event.op, kind: event.kind, id, sent: false };
        if (event.kind === 'create') {
          op.parent = event.parent === undefined ? null : event.parent;
          op.fields = { ...(event.fields || {}) };
          view.createOp(id, op.parent, op.fields);
        } else if (event.kind === 'patch') {
          op.fields = { ...(event.fields || {}) };
          view.patchOp(id, op.fields);
        } else {
          view.deleteOp(id);
        }
        pending.push(op);
        break;
      }
      case 'connect':
        if (event.epoch > currentEpoch) {
          currentEpoch = event.epoch;
          online = true;
          for (const op of pending) op.sent = false;
        }
        break;
      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;
      case 'flush': {
        if (!online) break;
        let sentCount = 0;
        for (const op of pending) if (op.sent) sentCount++;
        const ops = [];
        for (const op of pending) {
          if (sentCount >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            sentCount++;
            ops.push(op.op);
          }
        }
        if (ops.length) sent.push({ epoch: currentEpoch, ops });
        break;
      }
      case 'remote': {
        const old = base.get(event.id);
        const version = old ? old.version : 0;
        if (!(event.version > version)) break;
        if (event.deleted) {
          base.set(event.id, { version: event.version, deleted: true });
        } else {
          base.set(event.id, {
            version: event.version,
            deleted: false,
            parent: event.parent === undefined ? null : event.parent,
            fields: { ...(event.fields || {}) },
          });
        }
        rebase();
        break;
      }
      case 'ack': {
        if (event.epoch !== currentEpoch) break;
        if (pending.length === 0) break;
        const first = pending[0];
        if (first.op !== event.op || !first.sent) break;
        pending.shift();
        const old = base.get(first.id);
        const baseVersion = old ? old.version : 0;
        if (event.version > baseVersion) applyToBase(first, event.version);
        rebase();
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
    }
  }

  const records = [];
  for (const [id, e] of view.entries) {
    if (e.live && view.visible.get(id) === true) {
      const b = base.get(id);
      records.push({
        id,
        parent: e.parent,
        fields: { ...e.fields },
        version: b ? b.version : 0,
      });
    }
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, b] of base) {
    if (b.deleted) tombstones.push({ id, version: b.version });
  }
  tombstones.sort(byId);

  return {
    records,
    tombstones,
    pending: pending.map((op) => ({ op: op.op, sent: op.sent })),
    dropped,
    sent: sent.map((s) => ({ epoch: s.epoch, ops: s.ops.slice() })),
  };
}

/** @type {any[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(lists.map(run)) + '\n');
