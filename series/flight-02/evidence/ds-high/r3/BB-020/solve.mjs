import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  /** @type {Array<{ch: string, source: object|null}>} */
  const charList = [];
  const order = [];
  for (const cp of Array.from(base)) {
    const id = charList.length;
    charList.push({ ch: cp, source: null });
    order.push(id);
  }

  let nextKey = 0;
  const confirmedSet = new Set();
  let pending = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  function getVisible(enabled) {
    const hidden = new Set();
    for (const edit of enabled) {
      for (const id of edit.targets) hidden.add(id);
    }
    const vis = [];
    for (const id of order) {
      if (hidden.has(id)) continue;
      const node = charList[id];
      if (node.source === null || enabled.has(node.source)) vis.push(id);
    }
    return vis;
  }

  function createEdit(vis, at, remove, text, editId) {
    let offset = 0;
    let idx = 0;
    while (idx < vis.length && offset < at) {
      offset += charList[vis[idx]].ch.length;
      idx += 1;
    }
    const startIdx = idx;
    const predecessor = startIdx > 0 ? vis[startIdx - 1] : null;

    const targets = [];
    let pos = at;
    let j = startIdx;
    const endOffset = at + remove;
    while (j < vis.length && pos < endOffset) {
      const id = vis[j];
      targets.push(id);
      pos += charList[id].ch.length;
      j += 1;
    }

    const edit = {
      id: editId,
      key: nextKey++,
      targets: new Set(targets),
      inserts: [],
    };

    for (const cp of Array.from(text)) {
      const cid = charList.length;
      charList.push({ ch: cp, source: edit });
      edit.inserts.push(cid);
    }

    if (edit.inserts.length) {
      let insertAt;
      if (predecessor === null) {
        insertAt = 0;
      } else {
        insertAt = order.indexOf(predecessor) + 1;
      }
      order.splice(insertAt, 0, ...edit.inserts);
    }
    return edit;
  }

  function executeServer(event) {
    if (event.type === 'remote') {
      const vis = getVisible(confirmedSet);
      const edit = createEdit(vis, event.at, event.remove, event.text, null);
      confirmedSet.add(edit);
    } else if (event.type === 'ack') {
      if (pending.length) {
        const edit = pending.shift();
        confirmedSet.add(edit);
      }
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const enabled = new Set(confirmedSet);
        for (const edit of pending) enabled.add(edit);
        const vis = getVisible(enabled);
        const edit = createEdit(vis, event.at, event.remove, event.text, event.id);
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo': {
        if (pending.length) redo.push(pending.pop());
        break;
      }
      case 'redo': {
        if (redo.length) pending.push(redo.pop());
        break;
      }
      case 'remote':
      case 'ack': {
        const r = event.rev;
        if (r > rev && !buffer.has(r)) {
          buffer.set(r, event);
          while (buffer.has(rev + 1)) {
            const next = buffer.get(rev + 1);
            buffer.delete(rev + 1);
            executeServer(next);
            rev += 1;
          }
        }
        break;
      }
    }
  }

  const confirmedIds = getVisible(confirmedSet);
  let curIds = confirmedIds;
  const pendingOut = [];

  for (let i = 0; i < pending.length; i += 1) {
    const enabled = new Set(confirmedSet);
    for (let j = 0; j <= i; j += 1) enabled.add(pending[j]);
    const nextIds = getVisible(enabled);
    const newSet = new Set(nextIds);
    const common = [];
    for (const id of curIds) {
      if (newSet.has(id)) common.push(id);
    }

    const splices = [];
    let oi = 0;
    let ni = 0;
    let oldOffset = 0;
    for (let g = 0; g <= common.length; g += 1) {
      const sep = g < common.length ? common[g] : null;
      let oldGapLen = 0;
      while (oi < curIds.length && curIds[oi] !== sep) {
        oldGapLen += charList[curIds[oi]].ch.length;
        oi += 1;
      }
      let newText = '';
      while (ni < nextIds.length && nextIds[ni] !== sep) {
        newText += charList[nextIds[ni]].ch;
        ni += 1;
      }
      if (oldGapLen > 0 || newText.length > 0) {
        splices.push([oldOffset, oldGapLen, newText]);
      }
      oldOffset += oldGapLen;
      if (sep !== null) {
        oldOffset += charList[sep].ch.length;
        oi += 1;
        ni += 1;
      }
    }

    pendingOut.push({ id: pending[i].id, splices });
    curIds = nextIds;
  }

  const charOf = (id) => charList[id].ch;
  const confirmed = confirmedIds.map(charOf).join('');
  const text = curIds.map(charOf).join('');
  return { rev, confirmed, text, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
