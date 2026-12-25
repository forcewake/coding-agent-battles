import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  const charStr = [];
  const charLen = [];
  const charOwner = [];
  const hideConf = [];
  const hideDraft = [];
  const order = [];

  const nullOwner = null;

  for (const ch of base) {
    const id = charStr.length;
    charStr.push(ch);
    charLen.push(ch.length);
    charOwner.push(nullOwner);
    hideConf.push(0);
    hideDraft.push(0);
    order.push(id);
  }

  const queue = [];
  const redo = [];
  let rev = 0;
  const buffer = new Map();

  function view(mode) {
    const vis = [];
    for (const id of order) {
      const owner = charOwner[id];
      let exists;
      if (owner === null) exists = true;
      else if (monoState(owner) === 'confirmed') exists = true;
      else if (monoState(owner) === 'pending') exists = mode === 'draft';
      else exists = false;
      if (!exists) continue;
      if (mode === 'confirmed') {
        if (hideConf[id] === 0) vis.push(id);
      } else {
        if (hideDraft[id] === 0) vis.push(id);
      }
    }
    return vis;
  }

  function monoState(edit) {
    return edit.state;
  }

  function locate(vis, at, remove) {
    let idx = 0;
    let off = 0;
    while (idx < vis.length && off < at) {
      off += charLen[vis[idx]];
      idx++;
    }
    const start = idx;
    let end = idx;
    let left = remove;
    while (left > 0 && end < vis.length) {
      left -= charLen[vis[end]];
      end++;
    }
    const targets = vis.slice(start, end);
    const predecessor = start === 0 ? null : vis[start - 1];
    return { targets, predecessor };
  }

  function createEdit(kind, id, targets, predecessor, text, state) {
    const edit = { id, kind, targets, inserted: [], state };
    const newIds = [];
    for (const ch of text) {
      const cid = charStr.length;
      charStr.push(ch);
      charLen.push(ch.length);
      charOwner.push(edit);
      hideConf.push(0);
      hideDraft.push(0);
      newIds.push(cid);
    }
    if (newIds.length) {
      const pos = predecessor === null ? 0 : order.indexOf(predecessor) + 1;
      order.splice(pos, 0, ...newIds);
    }
    edit.inserted = newIds;
    return edit;
  }

  function executeRemote(event) {
    const vis = view('confirmed');
    const { targets, predecessor } = locate(vis, event.at, event.remove);
    const edit = createEdit('remote', event.id ?? null, targets, predecessor, event.text, 'confirmed');
    for (const id of targets) {
      hideConf[id]++;
      hideDraft[id]++;
    }
    return edit;
  }

  function executeAck(event) {
    if (!queue.length) return;
    const edit = queue.shift();
    edit.state = 'confirmed';
    for (const id of edit.targets) {
      hideConf[id]++;
    }
  }

  function acceptServer(event) {
    const r = event.rev;
    if (r <= rev || buffer.has(r)) return;
    buffer.set(r, event);
    while (buffer.has(rev + 1)) {
      const next = buffer.get(rev + 1);
      buffer.delete(rev + 1);
      if (next.type === 'remote') executeRemote(next);
      else executeAck(next);
      rev++;
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const vis = view('draft');
        const { targets, predecessor } = locate(vis, event.at, event.remove);
        const edit = createEdit('local', event.id, targets, predecessor, event.text, 'pending');
        for (const id of targets) {
          hideDraft[id]++;
        }
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo': {
        if (!queue.length) break;
        const edit = queue.pop();
        edit.state = 'redo';
        for (const id of edit.targets) {
          hideDraft[id]--;
        }
        redo.push(edit);
        break;
      }
      case 'redo': {
        if (!redo.length) break;
        const edit = redo.pop();
        edit.state = 'pending';
        for (const id of edit.targets) {
          hideDraft[id]++;
        }
        queue.push(edit);
        break;
      }
      case 'remote':
      case 'ack':
        acceptServer(event);
        break;
    }
  }

  const pendingIndex = new Map();
  queue.forEach((edit, idx) => pendingIndex.set(edit, idx));

  const prefHide = hideConf.slice();

  function prefixView(prefix) {
    const vis = [];
    for (const id of order) {
      const owner = charOwner[id];
      let exists;
      if (owner === null) exists = true;
      else if (owner.state === 'confirmed') exists = true;
      else if (owner.state === 'pending') {
        const idx = pendingIndex.get(owner);
        exists = idx !== undefined && idx < prefix;
      } else exists = false;
      if (exists && prefHide[id] === 0) vis.push(id);
    }
    return vis;
  }

  function textOf(vis) {
    let out = '';
    for (const id of vis) out += charStr[id];
    return out;
  }

  function makeSplices(before, after) {
    const bSet = new Set(before);
    const seps = [];
    for (const id of after) {
      if (bSet.has(id)) seps.push(id);
    }
    const splices = [];
    let bi = 0;
    let ai = 0;
    let oldOffset = 0;

    function emitGap(oldIds, newIds) {
      let oldLen = 0;
      for (const id of oldIds) oldLen += charLen[id];
      let newText = '';
      for (const id of newIds) newText += charStr[id];
      if (oldLen > 0 || newIds.length > 0) {
        splices.push([oldOffset, oldLen, newText]);
      }
      oldOffset += oldLen;
    }

    for (const sep of seps) {
      const oldGap = [];
      while (bi < before.length && before[bi] !== sep) {
        oldGap.push(before[bi]);
        bi++;
      }
      const newGap = [];
      while (ai < after.length && after[ai] !== sep) {
        newGap.push(after[ai]);
        ai++;
      }
      emitGap(oldGap, newGap);
      oldOffset += charLen[sep];
      bi++;
      ai++;
    }
    emitGap(before.slice(bi), after.slice(ai));
    return splices;
  }

  let current = prefixView(0);
  const confirmedText = textOf(current);
  const pending = [];

  for (let i = 0; i < queue.length; i++) {
    const edit = queue[i];
    for (const id of edit.targets) {
      prefHide[id]++;
    }
    const next = prefixView(i + 1);
    pending.push({ id: edit.id, splices: makeSplices(current, next) });
    current = next;
  }

  const text = textOf(current);
  return { rev, confirmed: confirmedText, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
