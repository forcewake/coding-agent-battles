import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

class View {
  constructor(base) {
    this.live = new Map();
    this.children = new Map();
    this.roots = new Set();
    this.visible = new Set();
    for (const [id, entry] of base) {
      if (!entry.deleted) {
        this.live.set(id, { parent: entry.parent, fields: { ...entry.fields } });
        this.addChild(entry.parent, id);
      }
    }
    const queue = [...this.roots];
    for (const id of queue) this.visible.add(id);
    while (queue.length) {
      const id = queue.pop();
      const kids = this.children.get(id);
      if (kids) {
        for (const c of kids) {
          if (!this.visible.has(c)) {
            this.visible.add(c);
            queue.push(c);
          }
        }
      }
    }
  }

  addChild(parent, id) {
    if (parent === null) {
      this.roots.add(id);
    } else {
      let kids = this.children.get(parent);
      if (!kids) {
        kids = new Set();
        this.children.set(parent, kids);
      }
      kids.add(id);
    }
  }

  removeChild(parent, id) {
    if (parent === null) {
      this.roots.delete(id);
    } else {
      const kids = this.children.get(parent);
      if (kids) kids.delete(id);
    }
  }

  isValid(op) {
    if (op.kind === 'create') {
      return !this.live.has(op.id)
        && (op.parent === null || this.visible.has(op.parent));
    }
    return this.visible.has(op.id);
  }

  apply(op) {
    if (op.kind === 'create') {
      this.live.set(op.id, { parent: op.parent, fields: { ...op.fields } });
      this.addChild(op.parent, op.id);
      if (op.parent === null || this.visible.has(op.parent)) {
        const queue = [op.id];
        this.visible.add(op.id);
        while (queue.length) {
          const id = queue.pop();
          const kids = this.children.get(id);
          if (kids) {
            for (const c of kids) {
              if (!this.visible.has(c)) {
                this.visible.add(c);
                queue.push(c);
              }
            }
          }
        }
      }
    } else if (op.kind === 'patch') {
      const row = this.live.get(op.id);
      for (const [k, v] of Object.entries(op.fields)) {
        if (v === null) delete row.fields[k];
        else row.fields[k] = v;
      }
    } else {
      const row = this.live.get(op.id);
      this.removeChild(row.parent, op.id);
      this.live.delete(op.id);
      const queue = [op.id];
      this.visible.delete(op.id);
      while (queue.length) {
        const id = queue.pop();
        const kids = this.children.get(id);
        if (kids) {
          for (const c of kids) {
            if (this.visible.delete(c)) queue.push(c);
          }
        }
      }
    }
  }
}

function run(events) {
  const base = new Map();
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let maxEpoch = 0;
  let view = new View(base);

  const baseVersion = (id) => {
    const entry = base.get(id);
    return entry ? entry.version : 0;
  };

  const rebase = () => {
    const next = new View(base);
    const kept = [];
    for (const op of pending) {
      if (!next.isValid(op)) {
        dropped.push(op.op);
        continue;
      }
      next.apply(op);
      kept.push(op);
    }
    pending = kept;
    view = next;
  };

  const markAllUnsent = () => {
    for (const op of pending) op.sent = false;
  };

  const applyAck = (op, version) => {
    const cur = base.get(op.id);
    if (version <= (cur ? cur.version : 0)) return;
    if (op.kind === 'create') {
      base.set(op.id, {
        version,
        deleted: false,
        parent: op.parent,
        fields: { ...op.fields },
      });
    } else if (op.kind === 'patch') {
      if (cur && !cur.deleted) {
        const fields = { ...cur.fields };
        for (const [k, v] of Object.entries(op.fields)) {
          if (v === null) delete fields[k];
          else fields[k] = v;
        }
        base.set(op.id, {
          version,
          deleted: false,
          parent: cur.parent,
          fields,
        });
      }
    } else {
      base.set(op.id, { version, deleted: true });
    }
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          kind: event.kind,
          id: event.id,
          parent: event.parent,
          fields: event.fields ? { ...event.fields } : undefined,
          sent: false,
        };
        if (view.isValid(op)) {
          view.apply(op);
          pending.push(op);
        }
        break;
      }
      case 'connect': {
        if (event.epoch <= maxEpoch) break;
        maxEpoch = event.epoch;
        epoch = event.epoch;
        online = true;
        markAllUnsent();
        break;
      }
      case 'disconnect': {
        online = false;
        markAllUnsent();
        break;
      }
      case 'flush': {
        if (!online) break;
        const batch = [];
        let sentCount = 0;
        for (const op of pending) if (op.sent) sentCount++;
        for (const op of pending) {
          if (sentCount >= event.max) break;
          if (!op.sent) {
            op.sent = true;
            sentCount++;
            batch.push(op.op);
          }
        }
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        if (event.version <= baseVersion(event.id)) break;
        if (event.deleted) {
          base.set(event.id, { version: event.version, deleted: true });
        } else {
          base.set(event.id, {
            version: event.version,
            deleted: false,
            parent: event.parent,
            fields: { ...event.fields },
          });
        }
        rebase();
        break;
      }
      case 'ack':
      case 'reject': {
        if (event.epoch !== epoch || pending.length === 0) break;
        const first = pending[0];
        if (!first.sent || first.op !== event.op) break;
        pending.shift();
        if (event.type === 'ack') {
          applyAck(first, event.version);
        } else {
          dropped.push(first.op);
        }
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const id of view.visible) {
    const row = view.live.get(id);
    records.push({
      id,
      parent: row.parent,
      fields: { ...row.fields },
      version: baseVersion(id),
    });
  }
  records.sort(byId);

  const tombstones = [];
  for (const [id, entry] of base) {
    if (entry.deleted) tombstones.push({ id, version: entry.version });
  }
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
