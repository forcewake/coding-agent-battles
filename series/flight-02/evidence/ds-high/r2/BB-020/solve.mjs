import { readFileSync } from 'node:fs';

function visibleChars(chars, activeEdits) {
  const hidden = new Set();
  for (const edit of activeEdits) {
    for (const target of edit.targets) hidden.add(target);
  }
  const view = [];
  for (const ch of chars) {
    if (hidden.has(ch)) continue;
    if (ch.origin !== null && !activeEdits.has(ch.origin)) continue;
    view.push(ch);
  }
  return view;
}

function viewString(view) {
  return view.map((c) => c.ch).join('');
}

function locateRange(view, at, remove) {
  let units = 0;
  let idx = 0;
  const n = view.length;
  while (idx < n) {
    const len = view[idx].ch.length;
    if (units + len > at) break;
    units += len;
    idx += 1;
  }
  const predecessor = idx > 0 ? view[idx - 1] : null;
  const targets = [];
  let remaining = remove;
  while (remaining > 0) {
    const ch = view[idx];
    targets.push(ch);
    remaining -= ch.ch.length;
    idx += 1;
  }
  return { predecessor, targets };
}

function insertText(chars, predecessor, text, origin) {
  const newChars = Array.from(text).map((ch) => ({ ch, origin }));
  let position;
  if (predecessor === null) {
    position = 0;
  } else {
    position = chars.indexOf(predecessor) + 1;
  }
  chars.splice(position, 0, ...newChars);
}

function computeSplices(beforeView, afterView) {
  const afterSet = new Set(afterView);
  const splices = [];
  let bPos = 0;
  let aPos = 0;
  let beforeUnits = 0;

  while (true) {
    let bSep = bPos;
    while (bSep < beforeView.length && !afterSet.has(beforeView[bSep])) {
      bSep += 1;
    }
    if (bSep < beforeView.length) {
      const separator = beforeView[bSep];
      let aSep = aPos;
      while (afterView[aSep] !== separator) aSep += 1;

      const oldPart = beforeView.slice(bPos, bSep);
      const newPart = afterView.slice(aPos, aSep);
      let removeUnits = 0;
      for (const ch of oldPart) removeUnits += ch.ch.length;
      if (oldPart.length > 0 || newPart.length > 0) {
        splices.push([
          beforeUnits,
          removeUnits,
          newPart.map((c) => c.ch).join(''),
        ]);
      }
      beforeUnits += removeUnits + separator.ch.length;
      bPos = bSep + 1;
      aPos = aSep + 1;
    } else {
      const oldPart = beforeView.slice(bPos);
      const newPart = afterView.slice(aPos);
      let removeUnits = 0;
      for (const ch of oldPart) removeUnits += ch.ch.length;
      if (oldPart.length > 0 || newPart.length > 0) {
        splices.push([
          beforeUnits,
          removeUnits,
          newPart.map((c) => c.ch).join(''),
        ]);
      }
      break;
    }
  }
  return splices;
}

function reconcile({ base, events }) {
  const chars = Array.from(base).map((ch) => ({ ch, origin: null }));
  const confirmedEdits = new Set();
  const pending = [];
  const redo = [];
  const seenRevisions = new Set();
  const buffer = new Map();
  let rev = 0;

  function draftEdits() {
    const active = new Set(confirmedEdits);
    for (const edit of pending) active.add(edit);
    return active;
  }

  function executeServer(event) {
    if (event.type === 'remote') {
      const view = visibleChars(chars, confirmedEdits);
      const { predecessor, targets } = locateRange(view, event.at, event.remove);
      const edit = { targets: new Set(targets) };
      insertText(chars, predecessor, event.text, edit);
      confirmedEdits.add(edit);
    } else if (event.type === 'ack') {
      const edit = pending.shift();
      confirmedEdits.add(edit);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = visibleChars(chars, draftEdits());
        const { predecessor, targets } = locateRange(view, event.at, event.remove);
        const edit = { id: event.id, targets: new Set(targets) };
        insertText(chars, predecessor, event.text, edit);
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length > 0) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length > 0) pending.push(redo.pop());
        break;
      case 'remote':
      case 'ack': {
        if (seenRevisions.has(event.rev)) break;
        seenRevisions.add(event.rev);
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          const next = buffer.get(rev + 1);
          buffer.delete(rev + 1);
          rev += 1;
          executeServer(next);
        }
        break;
      }
    }
  }

  const confirmedView = visibleChars(chars, confirmedEdits);
  const confirmed = viewString(confirmedView);

  const active = new Set(confirmedEdits);
  let beforeView = confirmedView;
  const pendingOut = [];
  for (const edit of pending) {
    active.add(edit);
    const afterView = visibleChars(chars, active);
    pendingOut.push({
      id: edit.id,
      splices: computeSplices(beforeView, afterView),
    });
    beforeView = afterView;
  }

  return {
    rev,
    confirmed,
    text: viewString(beforeView),
    pending: pendingOut,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
