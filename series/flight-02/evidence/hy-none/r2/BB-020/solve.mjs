import { readFileSync } from 'node:fs';

const utf16Len = (ch) => (ch.codePointAt(0) > 0xFFFF ? 2 : 1);
const textOf = (nodes) => nodes.map(n => n.ch).join('');

function reconcile({ base, events }) {
  const nodes = [];
  for (const ch of base) nodes.push({ ch, creator: null });

  const serverEdits = new Set();
  let pending = [];
  let redo = [];
  const buffer = new Map();
  let rev = 0;

  function visibleNodes(editSet) {
    const targeted = new Set();
    for (const e of editSet) {
      for (const t of e.targets) targeted.add(t);
    }
    const out = [];
    for (const n of nodes) {
      if (n.creator !== null && !editSet.has(n.creator)) continue;
      if (targeted.has(n)) continue;
      out.push(n);
    }
    return out;
  }

  function viewSet() {
    const s = new Set(serverEdits);
    for (const e of pending) s.add(e);
    return s;
  }

  function makeEdit(spec, viewEditSet) {
    const edit = { id: spec.id ?? null, targets: new Set(), created: [] };
    const vis = visibleNodes(viewEditSet);
    let cp = 0, u = 0;
    while (cp < vis.length && u < spec.at) {
      u += utf16Len(vis[cp].ch);
      cp++;
    }
    const pred = cp > 0 ? vis[cp - 1] : null;
    u = 0;
    let k = cp;
    while (k < vis.length && u < spec.remove) {
      u += utf16Len(vis[k].ch);
      edit.targets.add(vis[k]);
      k++;
    }
    const created = [];
    for (const ch of spec.text) {
      created.push({ ch, creator: edit });
    }
    edit.created = created;
    const pos = pred === null ? 0 : nodes.indexOf(pred) + 1;
    nodes.splice(pos, 0, ...created);
    return edit;
  }

  function executeRevision(ev) {
    if (ev.type === 'remote') {
      const edit = makeEdit(ev, serverEdits);
      serverEdits.add(edit);
    } else if (ev.type === 'ack') {
      const edit = pending.shift();
      serverEdits.add(edit);
    }
  }

  function offerRevision(ev) {
    if (ev.rev <= rev) return;
    if (!buffer.has(ev.rev)) buffer.set(ev.rev, ev);
    while (buffer.has(rev + 1)) {
      const next = buffer.get(rev + 1);
      buffer.delete(rev + 1);
      executeRevision(next);
      rev++;
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        pending.push(makeEdit(event, viewSet()));
        redo = [];
        break;
      case 'undo':
        if (pending.length) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length) pending.push(redo.pop());
        break;
      case 'remote':
      case 'ack':
        offerRevision(event);
        break;
    }
  }

  function splicesForPending() {
    let beforeSet = new Set(serverEdits);
    const result = [];
    for (const edit of pending) {
      const afterSet = new Set(beforeSet);
      afterSet.add(edit);
      const before = visibleNodes(beforeSet);
      const after = visibleNodes(afterSet);
      const bpos = new Map();
      const apos = new Map();
      before.forEach((n, i) => bpos.set(n, i));
      after.forEach((n, i) => apos.set(n, i));
      const separators = before.filter(n => apos.has(n));
      const splices = [];
      let bi = 0, ai = 0, atUtf16 = 0;
      for (const sep of separators) {
        const sb = bpos.get(sep);
        const sa = apos.get(sep);
        const oldGap = before.slice(bi, sb);
        const newGap = after.slice(ai, sa);
        if (oldGap.length || newGap.length) {
          splices.push([atUtf16, textOf(oldGap).length, textOf(newGap)]);
        }
        atUtf16 += textOf(before.slice(bi, sb + 1)).length;
        bi = sb + 1;
        ai = sa + 1;
      }
      const oldTail = before.slice(bi);
      const newTail = after.slice(ai);
      if (oldTail.length || newTail.length) {
        splices.push([atUtf16, textOf(oldTail).length, textOf(newTail)]);
      }
      result.push({ id: edit.id, splices });
      beforeSet = afterSet;
    }
    return result;
  }

  return {
    rev,
    confirmed: textOf(visibleNodes(serverEdits)),
    text: textOf(visibleNodes(viewSet())),
    pending: splicesForPending(),
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
