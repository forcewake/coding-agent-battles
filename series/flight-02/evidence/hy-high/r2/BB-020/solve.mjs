import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let nextCharId = 0;
  const chars = [];
  const edits = [];
  const pending = [];
  const redo = [];
  let rev = 0;
  const buffer = new Map();

  const addBase = (s) => {
    for (const cp of Array.from(s)) {
      chars.push({ id: nextCharId++, text: cp, insertEdit: null });
    }
  };

  const computeView = (included) => {
    const hidden = new Set();
    for (const edit of edits) {
      if (included(edit)) {
        for (const t of edit.targets) hidden.add(t);
      }
    }
    const view = [];
    for (const ch of chars) {
      if (ch.insertEdit && !included(ch.insertEdit)) continue;
      if (hidden.has(ch.id)) continue;
      view.push(ch);
    }
    return view;
  };

  const locate = (view, at, remove) => {
    let pos = 0;
    let pred = null;
    const targets = [];
    for (const ch of view) {
      const end = pos + ch.text.length;
      if (end <= at) pred = ch;
      else if (pos >= at && end <= at + remove) targets.push(ch.id);
      pos = end;
    }
    return { pred, targets };
  };

  const makeEdit = (id, text, pred, targets, confirmed) => {
    const edit = {
      id,
      confirmed,
      enabled: !confirmed,
      targets: new Set(targets),
      inserted: [],
    };
    const added = [];
    for (const cp of Array.from(text)) {
      const ch = { id: nextCharId++, text: cp, insertEdit: edit };
      added.push(ch);
      edit.inserted.push(ch.id);
    }
    const pos = pred ? chars.indexOf(pred) + 1 : 0;
    chars.splice(pos, 0, ...added);
    edits.push(edit);
    return edit;
  };

  const executeServer = (event) => {
    if (event.type === 'remote') {
      const view = computeView(e => e.confirmed);
      const { pred, targets } = locate(view, event.at, event.remove);
      makeEdit(null, event.text, pred, targets, true);
    } else {
      const edit = pending.shift();
      edit.confirmed = true;
      edit.enabled = false;
    }
  };

  const onServerEvent = (event) => {
    if (event.rev <= rev) return;
    if (!buffer.has(event.rev)) buffer.set(event.rev, event);
    while (buffer.has(rev + 1)) {
      const next = buffer.get(rev + 1);
      buffer.delete(rev + 1);
      executeServer(next);
      rev++;
    }
  };

  addBase(base);

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = computeView(e => e.confirmed || e.enabled);
        const { pred, targets } = locate(view, event.at, event.remove);
        const edit = makeEdit(event.id, event.text, pred, targets, false);
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo': {
        if (!pending.length) break;
        const edit = pending.pop();
        edit.enabled = false;
        redo.push(edit);
        break;
      }
      case 'redo': {
        if (!redo.length) break;
        const edit = redo.pop();
        edit.enabled = true;
        pending.push(edit);
        break;
      }
      case 'remote':
      case 'ack': {
        onServerEvent(event);
        break;
      }
    }
  }

  const confirmedView = computeView(e => e.confirmed);
  const draftView = computeView(e => e.confirmed || e.enabled);

  const splicesFor = (before, after) => {
    const afterIds = new Set(after.map(c => c.id));
    const sepIds = new Set(before.filter(c => afterIds.has(c.id)).map(c => c.id));
    const seps = before.filter(c => sepIds.has(c.id));
    const split = (view) => {
      const gaps = [[]];
      for (const ch of view) {
        if (sepIds.has(ch.id)) gaps.push([]);
        else gaps[gaps.length - 1].push(ch);
      }
      return gaps;
    };
    const oldGaps = split(before);
    const newGaps = split(after);
    const splices = [];
    let off = 0;
    for (let g = 0; g < oldGaps.length; g++) {
      let oldLen = 0;
      for (const ch of oldGaps[g]) oldLen += ch.text.length;
      const newText = newGaps[g].map(c => c.text).join('');
      if (oldLen > 0 || newText.length > 0) splices.push([off, oldLen, newText]);
      off += oldLen;
      if (g < seps.length) off += seps[g].text.length;
    }
    return splices;
  };

  const enabled = new Set();
  let before = confirmedView;
  const pendingOut = [];
  for (const edit of pending) {
    enabled.add(edit);
    const after = computeView(e => e.confirmed || enabled.has(e));
    pendingOut.push({ id: edit.id, splices: splicesFor(before, after) });
    before = after;
  }

  return {
    rev,
    confirmed: confirmedView.map(c => c.text).join(''),
    text: draftView.map(c => c.text).join(''),
    pending: pendingOut,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
