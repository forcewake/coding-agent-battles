import { readFileSync } from 'node:fs';

function utf16Offsets(list) {
  const off = new Array(list.length + 1);
  off[0] = 0;
  for (let i = 0; i < list.length; i++) {
    off[i + 1] = off[i] + list[i].ch.length;
  }
  return off;
}

function indexAtOffset(offsets, target) {
  for (let i = 0; i < offsets.length; i++) {
    if (offsets[i] === target) return i;
  }
  return offsets.length - 1;
}

function reconcile({ base, events }) {
  const master = [...base].map(ch => ({
    ch,
    isBase: true,
    origin: null,
    hiddenInConfirmed: false,
  }));

  let rev = 0;
  const pending = [];
  const redo = [];
  const buffer = new Map();

  function confirmedVisible() {
    const out = [];
    for (const c of master) {
      if (!c.hiddenInConfirmed && (c.isBase || c.origin.inConfirmed)) out.push(c);
    }
    return out;
  }

  function draftVisible(pendList) {
    const pSet = new Set(pendList);
    const tSet = new Set();
    for (const e of pendList) {
      for (const t of e.targets) tSet.add(t);
    }
    const out = [];
    for (const c of master) {
      if (c.hiddenInConfirmed || tSet.has(c)) continue;
      if (c.isBase || c.origin.inConfirmed || pSet.has(c.origin)) out.push(c);
    }
    return out;
  }

  function createEdit(id, text, vis, at, remove) {
    const offsets = utf16Offsets(vis);
    const startIdx = indexAtOffset(offsets, at);
    const endIdx = indexAtOffset(offsets, at + remove);
    const targets = vis.slice(startIdx, endIdx);
    const edit = { id, targets, inConfirmed: false, chars: [] };
    const newChars = [...text].map(ch => ({
      ch,
      isBase: false,
      origin: edit,
      hiddenInConfirmed: false,
    }));
    edit.chars = newChars;
    const insIdx = at === 0 ? 0 : master.indexOf(vis[startIdx - 1]) + 1;
    master.splice(insIdx, 0, ...newChars);
    return edit;
  }

  function execRemote(ev) {
    const vis = confirmedVisible();
    const edit = createEdit(null, ev.text, vis, ev.at, ev.remove);
    edit.inConfirmed = true;
    for (const t of edit.targets) t.hiddenInConfirmed = true;
  }

  function execAck() {
    const edit = pending.shift();
    edit.inConfirmed = true;
    for (const t of edit.targets) t.hiddenInConfirmed = true;
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const vis = draftVisible(pending);
        const edit = createEdit(event.id, event.text, vis, event.at, event.remove);
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length) pending.push(redo.pop());
        break;
      case 'remote':
      case 'ack': {
        if (event.rev <= rev || buffer.has(event.rev)) break;
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          const next = buffer.get(rev + 1);
          buffer.delete(rev + 1);
          if (next.type === 'remote') execRemote(next);
          else execAck();
          rev = next.rev;
        }
        break;
      }
    }
  }

  const finalConfirmedList = confirmedVisible();
  const confirmedText = finalConfirmedList.map(c => c.ch).join('');
  const draftText = draftVisible(pending).map(c => c.ch).join('');

  const pendingOut = [];
  const simEnabled = [];
  for (const edit of pending) {
    const before = draftVisible(simEnabled);
    simEnabled.push(edit);
    const after = draftVisible(simEnabled);

    const afterIndex = new Map();
    for (let i = 0; i < after.length; i++) afterIndex.set(after[i], i);

    const bounds = [[-1, -1]];
    for (let i = 0; i < before.length; i++) {
      const j = afterIndex.get(before[i]);
      if (j !== undefined) bounds.push([i, j]);
    }
    bounds.push([before.length, after.length]);

    const offBefore = utf16Offsets(before);
    const splices = [];
    for (let k = 0; k + 1 < bounds.length; k++) {
      const ib0 = bounds[k][0] + 1;
      const ib1 = bounds[k + 1][0];
      const ia0 = bounds[k][1] + 1;
      const ia1 = bounds[k + 1][1];
      if (ib1 === ib0 && ia1 === ia0) continue;
      const at = offBefore[ib0];
      const remove = offBefore[ib1] - offBefore[ib0];
      const text = after.slice(ia0, ia1).map(c => c.ch).join('');
      splices.push([at, remove, text]);
    }
    splices.sort((a, b) => a[0] - b[0]);
    pendingOut.push({ id: edit.id, splices });
  }

  return { rev, confirmed: confirmedText, text: draftText, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
