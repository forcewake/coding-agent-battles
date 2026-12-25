import { readFileSync } from 'node:fs';

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

function cloneFields(fields) {
  return fields == null ? {} : { ...fields };
}

function baseVersion(base, id) {
  const entry = base.get(id);
  return entry ? entry.version : 0;
}

function isLive(entry) {
  return entry != null && entry.kind === 'live';
}

function buildView(base, pending) {
  const view = new Map();

  for (const [id, entry] of base) {
    if (entry.kind === 'live') {
      view.set(id, {
        kind: 'live',
        parent: entry.parent,
        fields: cloneFields(entry.fields),
        version: entry.version,
      });
    } else {
      view.set(id, { kind: 'tombstone', version: entry.version });
    }
  }

  const visibleCache = new Map();

  function visible(id, stack) {
    if (visibleCache.has(id)) return visibleCache.get(id);
    if (stack.has(id)) return false;

    const entry = view.get(id);
    if (!isLive(entry)) {
      visibleCache.set(id, false);
      return false;
    }
    if (entry.parent === null) {
      visibleCache.set(id, true);
      return true;
    }

    const nextStack = new Set(stack);
    nextStack.add(id);
    const result = visible(entry.parent, nextStack);
    visibleCache.set(id, result);
    return result;
  }

  function refreshVisibility() {
    visibleCache.clear();
    for (const id of view.keys()) {
      if (isLive(view.get(id))) visible(id, new Set());
    }
  }

  refreshVisibility();

  const surviving = [];
  const dropped = [];

  for (const op of pending) {
    let valid = false;

    if (op.kind === 'create') {
      const entry = view.get(op.id);
      valid = !isLive(entry)
        && (op.parent === null
          || (op.parent != null && visible(op.parent, new Set())));
      if (valid) {
        view.set(op.id, {
          kind: 'live',
          parent: op.parent,
          fields: cloneFields(op.fields),
          version: baseVersion(base, op.id),
        });
        visibleCache.clear();
      }
    } else if (op.kind === 'patch') {
      const entry = view.get(op.id);
      valid = isLive(entry) && visible(op.id, new Set());
      if (valid) {
        for (const [key, value] of Object.entries(op.fields)) {
          if (value === null) delete entry.fields[key];
          else entry.fields[key] = value;
        }
        visibleCache.clear();
      }
    } else if (op.kind === 'delete') {
      const entry = view.get(op.id);
      valid = isLive(entry) && visible(op.id, new Set());
      if (valid) {
        view.set(op.id, {
          kind: 'tombstone',
          version: baseVersion(base, op.id),
        });
        visibleCache.clear();
      }
    }

    if (valid) surviving.push(op);
    else dropped.push(op.op);
  }

  return { view, surviving, dropped };
}

function rebase(base, pending) {
  const result = buildView(base, pending);
  return result;
}

/** @param {SyncEvent[]} events */
function run(events) {
  /** @type {Map<string, any>} */
  const base = new Map();
  /** @type {any[]} */
  let pending = [];
  const dropped = [];
  const sent = [];
  let online = false;
  let epoch = 0;
  let acceptedEpoch = 0;
  let view = new Map();

  function doRebase() {
    const result = rebase(base, pending);
    pending = result.surviving;
    for (const opId of result.dropped) dropped.push(opId);
    view = result.view;
  }

  doRebase();

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const result = rebase(base, pending);
        view = result.view;

        const row = view.get(event.id);
        let valid = false;

        if (event.kind === 'create') {
          valid = !isLive(row)
            && (event.parent === null
              || (event.parent != null
                && (function () {
                  const cache = new Map();
                  function visibleLocal(id, stack) {
                    if (cache.has(id)) return cache.get(id);
                    if (stack.has(id)) return false;
                    const entry = view.get(id);
                    if (!isLive(entry)) {
                      cache.set(id, false);
                      return false;
                    }
                    if (entry.parent === null) {
                      cache.set(id, true);
                      return true;
                    }
                    const next = new Set(stack);
                    next.add(id);
                    const answer = visibleLocal(entry.parent, next);
                    cache.set(id, answer);
                    return answer;
                  }
                  return visibleLocal(event.parent, new Set());
                })()));
        } else if (event.kind === 'patch') {
          const cache = new Map();
          function visibleLocal(id, stack) {
            if (cache.has(id)) return cache.get(id);
            if (stack.has(id)) return false;
            const entry = view.get(id);
            if (!isLive(entry)) {
              cache.set(id, false);
              return false;
            }
            if (entry.parent === null) {
              cache.set(id, true);
              return true;
            }
            const next = new Set(stack);
            next.add(id);
            const answer = visibleLocal(entry.parent, next);
            cache.set(id, answer);
            return answer;
          }
          valid = isLive(row) && visibleLocal(event.id, new Set());
        } else if (event.kind === 'delete') {
          const cache = new Map();
          function visibleLocal(id, stack) {
            if (cache.has(id)) return cache.get(id);
            if (stack.has(id)) return false;
            const entry = view.get(id);
            if (!isLive(entry)) {
              cache.set(id, false);
              return false;
            }
            if (entry.parent === null) {
              cache.set(id, true);
              return true;
            }
            const next = new Set(stack);
            next.add(id);
            const answer = visibleLocal(entry.parent, next);
            cache.set(id, answer);
            return answer;
          }
          valid = isLive(row) && visibleLocal(event.id, new Set());
        }

        if (!valid) break;

        pending.push({
          op: event.op,
          id: event.id,
          kind: event.kind,
          sent: false,
          parent: event.kind === 'create' ? event.parent : undefined,
          fields: event.kind === 'patch'
            ? cloneFields(event.fields)
            : event.kind === 'create'
              ? cloneFields(event.fields)
              : undefined,
        });
        doRebase();
        break;
      }

      case 'connect': {
        if (event.epoch <= acceptedEpoch) break;
        acceptedEpoch = event.epoch;
        epoch = event.epoch;
        online = true;
        for (const op of pending) op.sent = false;
        break;
      }

      case 'disconnect':
        online = false;
        for (const op of pending) op.sent = false;
        break;

      case 'flush': {
        if (!online) break;
        const batch = [];
        while (pending.filter(op => op.sent).length < event.max) {
          const op = pending.find(candidate => !candidate.sent);
          if (!op) break;
          op.sent = true;
          batch.push(op);
        }
        if (batch.length) {
          sent.push({ epoch, ops: batch.map(op => op.op) });
        }
        break;
      }

      case 'remote': {
        const old = base.get(event.id);
        const oldVersion = old ? old.version : 0;
        if (event.version <= oldVersion) break;

        if (event.deleted === true) {
          base.set(event.id, { kind: 'tombstone', version: event.version });
        } else {
          base.set(event.id, {
            kind: 'live',
            parent: event.parent,
            fields: cloneFields(event.fields),
            version: event.version,
          });
        }
        doRebase();
        break;
      }

      case 'ack': {
        if (event.epoch !== epoch) break;
        if (pending.length === 0) break;
        const done = pending[0];
        if (!done.sent || done.op !== event.op) break;

        pending.shift();
        const old = base.get(done.id);
        const oldVersion = old ? old.version : 0;

        if (event.version > oldVersion) {
          if (done.kind === 'create') {
            base.set(done.id, {
              kind: 'live',
              parent: done.parent,
              fields: cloneFields(done.fields),
              version: event.version,
            });
          } else if (done.kind === 'patch') {
            const entry = base.get(done.id);
            if (isLive(entry)) {
              for (const [key, value] of Object.entries(done.fields)) {
                if (value === null) delete entry.fields[key];
                else entry.fields[key] = value;
              }
              entry.version = event.version;
            }
          } else if (done.kind === 'delete') {
            base.set(done.id, {
              kind: 'tombstone',
              version: event.version,
            });
          }
        }
        doRebase();
        break;
      }

      case 'reject': {
        if (event.epoch !== epoch) break;
        if (pending.length === 0) break;
        const done = pending[0];
        if (!done.sent || done.op !== event.op) break;

        pending.shift();
        dropped.push(done.op);
        doRebase();
        break;
      }
    }
  }

  const records = [];
  for (const [id, entry] of view) {
    if (!isLive(entry)) continue;
    if (entry.parent !== null && !isVisibleView(view, entry.parent)) continue;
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
    if (entry.kind === 'tombstone') {
      tombstones.push({ id, version: entry.version });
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

function isVisibleView(view, id) {
  const cache = new Map();
  function visible(entryId, stack) {
    if (cache.has(entryId)) return cache.get(entryId);
    if (stack.has(entryId)) return false;
    const entry = view.get(entryId);
    if (!isLive(entry)) return false;
    if (entry.parent === null) {
      cache.set(entryId, true);
      return true;
    }
    const next = new Set(stack);
    next.add(entryId);
    const answer = visible(entry.parent, next);
    cache.set(entryId, answer);
    return answer;
  }
  return visible(id, new Set());
}

/** @type {SyncEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
