import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let nextId = 0;
  /** Global permanent order of character identities. */
  const order = Array.from(base, ch => ({ id: nextId++, ch }));
  const baseIds = order.map(n => n.id);
  /** @type {Array<{target: Set<number>, inserted: Array<object>}>} */
  const confirmedEdits = [];
  const pending = [];
  const redo = [];
  let rev = 0;
  const buffer = new Map();
  const received = new Set();

  function viewNodes(edits) {
    const present = new Set(baseIds);
    const hidden = new Set();
    for (const e of edits) {
      for (const n of e.inserted) present.add(n.id);
      for (const id of e.target) hidden.add(id);
    }
    return order.filter(n => present.has(n.id) && !hidden.has(n.id));
  }

  function locate(view, at, remove) {
    let pos = 0;
    let pred = null;
    const target = new Set();
    for (const n of view) {
      const end = pos + n.ch.length;
      if (end <= at) pred = n;
      else if (pos < at + remove) target.add(n.id);
      pos = end;
    }
    return { pred, target };
  }

  function insertChars(text, pred) {
    const nodes = Array.from(text, ch => ({ id: nextId++, ch }));
    if (pred === null) order.unshift(...nodes);
    else order.splice(order.indexOf(pred) + 1, 0, ...nodes);
    return nodes;
  }

  function splices(before, after) {
    const vb = new Set(before.map(n => n.id));
    const va = new Set(after.map(n => n.id));
    const result = [];
    let offset = 0;
    let oldGap = '';
    let newGap = '';
    const flush = () => {
      if (oldGap.length || newGap.length) result.push([offset, oldGap.length, newGap]);
      offset += oldGap.length;
      oldGap = '';
      newGap = '';
    };
    for (const n of order) {
      const inB = vb.has(n.id);
      const inA = va.has(n.id);
      if (inB && inA) {
        flush();
        offset += n.ch.length;
      } else {
        if (inB) oldGap += n.ch;
        if (inA) newGap += n.ch;
      }
    }
    flush();
    return result;
  }

  for (const event of events) {
    if (event.type === 'local') {
      const { pred, target } = locate(viewNodes(confirmedEdits.concat(pending)), event.at, event.remove);
      const inserted = insertChars(event.text, pred);
      pending.push({ id: event.id, target, inserted });
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (pending.length) redo.push(pending.pop());
    } else if (event.type === 'redo') {
      if (redo.length) pending.push(redo.pop());
    } else if (event.type === 'remote' || event.type === 'ack') {
      if (received.has(event.rev)) continue;
      received.add(event.rev);
      buffer.set(event.rev, event);
      while (buffer.has(rev + 1)) {
        const e = buffer.get(rev + 1);
        buffer.delete(rev + 1);
        if (e.type === 'remote') {
          const { pred, target } = locate(viewNodes(confirmedEdits), e.at, e.remove);
          const inserted = insertChars(e.text, pred);
          confirmedEdits.push({ target, inserted });
        } else {
          const edit = pending.shift();
          confirmedEdits.push(edit);
        }
        rev++;
      }
    }
  }

  let view = viewNodes(confirmedEdits);
  const confirmed = view.map(n => n.ch).join('');
  const active = [];
  const pendingOut = [];
  for (const edit of pending) {
    active.push(edit);
    const next = viewNodes(confirmedEdits.concat(active));
    pendingOut.push({ id: edit.id, splices: splices(view, next) });
    view = next;
  }

  return {
    rev,
    confirmed,
    text: view.map(n => n.ch).join(''),
    pending: pendingOut,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
