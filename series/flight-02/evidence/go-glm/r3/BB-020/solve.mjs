import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  // Identity list: every code point ever inserted, in permanent order.
  const chars = [];
  for (const cp of Array.from(base)) chars.push({ cp, origin: null, targetedBy: [] });

  const confirmedEdits = new Set();
  let pending = [];
  let redo = [];
  let rev = 0;
  const seen = new Set();
  const buffer = new Map();

  const draftView = () => {
    const view = new Set(confirmedEdits);
    for (const e of pending) view.add(e);
    return view;
  };

  const visibleInView = (view) => {
    const out = [];
    for (const ch of chars) {
      if ((ch.origin === null || view.has(ch.origin))
          && !ch.targetedBy.some(e => view.has(e))) out.push(ch);
    }
    return out;
  };

  // Fix an edit's targets and anchor against `view`, then place its text.
  const placeEdit = (edit, view, at, remove, text) => {
    const vis = visibleInView(view);
    let pred = null;
    let off = 0;
    for (const ch of vis) {
      const len = ch.cp.length;
      if (off + len <= at) pred = ch;
      if (off >= at && off + len <= at + remove) ch.targetedBy.push(edit);
      off += len;
    }
    const pos = pred === null ? 0 : chars.indexOf(pred) + 1;
    if (text) {
      const fresh = Array.from(text).map(cp => ({ cp, origin: edit, targetedBy: [] }));
      chars.splice(pos, 0, ...fresh);
    }
  };

  const execServer = (ev) => {
    if (ev.type === 'remote') {
      const edit = {};
      placeEdit(edit, confirmedEdits, ev.at, ev.remove, ev.text);
      confirmedEdits.add(edit);
    } else {
      const first = pending.shift();
      if (first !== undefined) confirmedEdits.add(first);
    }
    rev = ev.rev;
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = { id: event.id };
        placeEdit(edit, draftView(), event.at, event.remove, event.text);
        pending.push(edit);
        redo = [];
        break;
      }
      case 'undo':
        if (pending.length) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length) pending.push(redo.pop());
        break;
      default: {
        const r = event.rev;
        if (seen.has(r) || r <= rev) break;
        seen.add(r);
        if (r === rev + 1) {
          execServer(event);
          while (buffer.has(rev + 1)) {
            const next = buffer.get(rev + 1);
            execServer(next);
            buffer.delete(rev);
          }
        } else {
          buffer.set(r, event);
        }
        break;
      }
    }
  }

  const confirmed = visibleInView(confirmedEdits).map(c => c.cp).join('');
  const text = visibleInView(draftView()).map(c => c.cp).join('');

  const pendingOut = [];
  let view = new Set(confirmedEdits);
  for (const edit of pending) {
    const beforeSet = new Set(visibleInView(view));
    const afterView = new Set(view);
    afterView.add(edit);
    const afterSet = new Set(visibleInView(afterView));
    const splices = [];
    let oldRun = '';
    let newRun = '';
    let oldRunLen = 0;
    let beforeLen = 0;
    for (const ch of chars) {
      const inB = beforeSet.has(ch);
      const inA = afterSet.has(ch);
      if (inB && inA) {
        if (oldRunLen > 0 || newRun.length > 0) {
          splices.push([beforeLen, oldRunLen, newRun]);
        }
        beforeLen += oldRunLen + ch.cp.length;
        oldRun = '';
        newRun = '';
        oldRunLen = 0;
      } else {
        if (inB) {
          oldRun += ch.cp;
          oldRunLen += ch.cp.length;
        }
        if (inA) newRun += ch.cp;
      }
    }
    if (oldRunLen > 0 || newRun.length > 0) {
      splices.push([beforeLen, oldRunLen, newRun]);
    }
    pendingOut.push({ id: edit.id, splices });
    view = afterView;
  }

  return { rev, confirmed, text, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
