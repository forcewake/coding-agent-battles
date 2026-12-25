import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function cloneFields(fields) {
  return fields ? { ...fields } : {};
}

function applyPatchFields(target, fields) {
  if (!fields) return;
  for (const [key, value] of Object.entries(fields)) {
    if (value === null) delete target[key];
    else target[key] = value;
  }
}

function computeVisible(view) {
  const children = new Map();
  const stack = [];
  for (const [id, entry] of view) {
    if (entry.deleted) continue;
    if (entry.parent === null) {
      stack.push(id);
    } else {
      let list = children.get(entry.parent);
      if (!list) {
        list = [];
        children.set(entry.parent, list);
      }
      list.push(id);
    }
  }
  const visible = new Set();
  while (stack.length) {
    const id = stack.pop();
    if (visible.has(id)) continue;
    const entry = view.get(id);
    if (!entry || entry.deleted) continue;
    visible.add(id);
    const kids = children.get(id);
    if (kids) {
      for (const child of kids) {
        if (!visible.has(child)) stack.push(child);
      }
    }
  }
  return visible;
}

function applyViewOp(view, op) {
  const existing = view.get(op.id);
  const version = existing ? existing.version : 0;
  if (op.kind === 'create') {
    view.set(op.id, {
      version,
      parent: op.parent,
      fields: cloneFields(op.fields),
    });
    return true;
  }
  if (op.kind === 'patch') {
    const entry = view.get(op.id);
    applyPatchFields(entry.fields, op.fields);
    return false;
  }
  view.set(op.id, { version, deleted: true });
  return true;
}

function opValidInView(view, visible, op) {
  if (op.kind === 'create') {
    const existing = view.get(op.id);
    if (existing && !existing.deleted) return false;
    return op.parent === null || visible.has(op.parent);
  }
  return visible.has(op.id);
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map();
  /** @type {Array<any>} */
  let pending = [];
  /** @type {Map<string, any>} */
  let view = new Map();
  /** @type {Set<string>} */
  let visible = new Set();
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let greatestEpoch = 0;

  function rebase() {
    const nextView = new Map();
    for (const [id, entry] of base) {
      if (entry.deleted) {
        nextView.set(id, { version: entry.version, deleted: true });
      } else {
        nextView.set(id, {
          version: entry.version,
          parent: entry.parent,
          fields: cloneFields(entry.fields),
        });
      }
    }
    let nextVisible = computeVisible(nextView);
    const survivors = [];
    for (const op of pending) {
      if (opValidInView(nextView, nextVisible, op)) {
        const changed = applyViewOp(nextView, op);
        survivors.push(op);
        if (changed) nextVisible = computeVisible(nextView);
      } else {
        dropped.push(op.op);
      }
    }
    view = nextView;
    visible = nextVisible;
    pending = survivors;
  }

  function applyAckToBase(op, version) {
    if (op.kind === 'create') {
      base.set(op.id, {
        version,
        parent: op.parent,
        fields: cloneFields(op.fields),
      });
    } else if (op.kind === 'patch') {
      const entry = base.get(op.id);
      if (entry && !entry.deleted) {
        applyPatchFields(entry.fields, op.fields);
        entry.version = version;
      } else if (entry) {
        entry.version = version;
      } else {
        base.set(op.id, {
          version,
          parent: null,
          fields: cloneFields(op.fields),
        });
      }
    } else {
      base.set(op.id, { version, deleted: true });
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const op = {
          op: event.op,
          id: event.id,
          kind: event.kind,
          parent: event.parent,
          fields: cloneFields(event.fields),
          sent: false,
        };
        if (opValidInView(view, visible, op)) {
          pending.push(op);
          rebase();
        }
        break;
      }
      case 'connect':
        if (event.epoch > greatestEpoch) {
          greatestEpoch = event.epoch;
          epoch = event.epoch;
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
        if (batch.length) sent.push({ epoch, ops: batch });
        break;
      }
      case 'remote': {
        const entry = base.get(event.id);
        const baseVersion = entry ? entry.version : 0;
        if (event.version > baseVersion) {
          if (event.deleted) {
            base.set(event.id, { version: event.version, deleted: true });
          } else {
            base.set(event.id, {
              version: event.version,
              parent: event.parent,
              fields: cloneFields(event.fields),
            });
          }
          rebase();
        }
        break;
      }
      case 'ack': {
        const first = pending[0];
        if (
          event.epoch !== epoch ||
          !first ||
          first.op !== event.op ||
          !first.sent
        ) {
          break;
        }
        const op = pending.shift();
        const entry = base.get(op.id);
        const baseVersion = entry ? entry.version : 0;
        if (event.version > baseVersion) {
          applyAckToBase(op, event.version);
        }
        rebase();
        break;
      }
      case 'reject': {
        const first = pending[0];
        if (
          event.epoch !== epoch ||
          !first ||
          first.op !== event.op ||
          !first.sent
        ) {
          break;
        }
        const op = pending.shift();
        dropped.push(op.op);
        rebase();
        break;
      }
    }
  }

  const records = [];
  for (const id of visible) {
    const entry = view.get(id);
    records.push({
      id,
      parent: entry.parent,
      fields: cloneFields(entry.fields),
      version: entry.version,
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
    pending: pending.map((op) => ({ op: op.op, sent: op.sent })),
    dropped,
    sent,
  };
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
