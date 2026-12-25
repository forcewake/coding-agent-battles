import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  // Permanent master sequence of all character tokens (never removed or reordered).
  const S = [];
  for (const ch of base) {
    S.push({ str: ch, creator: null, hiders: [] });
  }

  const confirmedEdits = new Set();
  const queue = [];
  const redo = [];
  let rev = 0;
  const seenRevs = new Set();
  const buffer = new Map();

  function visibleTokens(activeSet) {
    const out = [];
    for (let i = 0; i < S.length; i++) {
      const tok = S[i];
      if (tok.creator !== null && !activeSet.has(tok.creator)) continue;
      let hidden = false;
      const hiders = tok.hiders;
      for (let h = 0; h < hiders.length; h++) {
        if (activeSet.has(hiders[h])) {
          hidden = true;
          break;
        }
      }
      if (!hidden) out.push(tok);
    }
    return out;
  }

  function draftTokenSet() {
    const s = new Set(confirmedEdits);
    for (let i = 0; i < queue.length; i++) s.add(queue[i]);
    return s;
  }

  function makeEditInView(editId, at, remove, text, creatorSet) {
    const vis = visibleTokens(creatorSet);
    const end = at + remove;
    const targets = [];
    let anchor = null;
    let pos = 0;
    for (let i = 0; i < vis.length; i++) {
      const tok = vis[i];
      const nextPos = pos + tok.str.length;
      if (pos >= at && nextPos <= end) targets.push(tok);
      if (nextPos <= at) anchor = tok;
      pos = nextPos;
    }

    const eObj = { id: editId };
    const newTokens = [];
    for (const ch of text) {
      const tok = { str: ch, creator: eObj, hiders: [] };
      newTokens.push(tok);
    }
    const insertPos = anchor === null ? 0 : S.indexOf(anchor) + 1;
    if (newTokens.length > 0) {
      S.splice(insertPos, 0, ...newTokens);
    }
    for (let i = 0; i < targets.length; i++) {
      targets[i].hiders.push(eObj);
    }
    return eObj;
  }

  function execRemote(ev) {
    const eObj = makeEditInView(null, ev.at, ev.remove, ev.text, confirmedEdits);
    confirmedEdits.add(eObj);
  }

  function execAck(ev) {
    const q = queue.shift();
    confirmedEdits.add(q);
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const eObj = makeEditInView(event.id, event.at, event.remove, event.text, draftTokenSet());
        queue.push(eObj);
        redo.length = 0;
        break;
      }
      case 'undo': {
        if (queue.length) redo.push(queue.pop());
        break;
      }
      case 'redo': {
        if (redo.length) queue.push(redo.pop());
        break;
      }
      case 'remote':
      case 'ack': {
        if (!seenRevs.has(event.rev)) {
          seenRevs.add(event.rev);
          buffer.set(event.rev, event);
          while (buffer.has(rev + 1)) {
            const next = rev + 1;
            const ev = buffer.get(next);
            buffer.delete(next);
            if (ev.type === 'remote') execRemote(ev);
            else execAck(ev);
            rev = next;
          }
        }
        break;
      }
    }
  }

  const confirmedTokens = visibleTokens(confirmedEdits);
  const confirmed = confirmedTokens.map(t => t.str).join('');

  const pending = [];
  const activeSet = new Set(confirmedEdits);
  let viewBefore = confirmedTokens;

  for (const q of queue) {
    activeSet.add(q);
    const viewAfter = visibleTokens(activeSet);

    const indexBefore = new Map();
    for (let i = 0; i < viewBefore.length; i++) indexBefore.set(viewBefore[i], i);
    const indexAfter = new Map();
    for (let j = 0; j < viewAfter.length; j++) indexAfter.set(viewAfter[j], j);

    const offStart = new Array(viewBefore.length + 1);
    let acc = 0;
    for (let i = 0; i < viewBefore.length; i++) {
      offStart[i] = acc;
      acc += viewBefore[i].str.length;
    }
    offStart[viewBefore.length] = acc;

    const inAfter = new Set(viewAfter);
    const common = [];
    for (let i = 0; i < viewBefore.length; i++) {
      if (inAfter.has(viewBefore[i])) common.push(viewBefore[i]);
    }

    const splices = [];
    let prevB = -1;
    let prevA = -1;
    for (let si = 0; si <= common.length; si++) {
      const hasSep = si < common.length;
      const nextB = hasSep ? indexBefore.get(common[si]) : viewBefore.length;
      const nextA = hasSep ? indexAfter.get(common[si]) : viewAfter.length;

      const at = offStart[prevB + 1];
      const remove = offStart[nextB] - at;
      const newCount = nextA - prevA - 1;
      if (nextB > prevB + 1 || newCount > 0) {
        const parts = [];
        for (let k = prevA + 1; k < nextA; k++) parts.push(viewAfter[k].str);
        splices.push([at, remove, parts.join('')]);
      }

      prevB = nextB;
      prevA = nextA;
    }

    pending.push({ id: q.id, splices });
    viewBefore = viewAfter;
  }

  const text = viewBefore.map(t => t.str).join('');
  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(sessions.map(reconcile)));
