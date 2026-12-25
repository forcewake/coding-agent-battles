import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  const chars = [];
  let nextCharId = 0;

  function makeChar(ch, origin) {
    return { id: nextCharId++, ch, origin, targetConf: 0, targetDraft: 0 };
  }

  for (const ch of base) chars.push(makeChar(ch, null));

  function visible(mode) {
    const out = [];
    for (const c of chars) {
      const o = c.origin;
      let originOk;
      if (o === null) originOk = true;
      else if (mode === 'confirmed') originOk = o.status === 'executed';
      else originOk = o.status === 'executed' || o.status === 'pending';
      if (!originOk) continue;
      const blocked = mode === 'confirmed' ? c.targetConf > 0 : c.targetDraft > 0;
      if (!blocked) out.push(c);
    }
    return out;
  }

  function locateRange(seq, at, remove) {
    let acc = 0;
    let start = -1;
    let end = -1;
    for (let i = 0; i <= seq.length; i++) {
      if (acc === at && start < 0) start = i;
      if (acc === at + remove && end < 0) end = i;
      if (i < seq.length) acc += seq[i].ch.length;
    }
    if (start < 0) start = seq.length;
    if (end < 0) end = seq.length;
    return {
      targets: seq.slice(start, end),
      predecessor: start > 0 ? seq[start - 1] : null,
    };
  }

  function insertChars(newChars, predecessor) {
    if (newChars.length === 0) return;
    let index = 0;
    if (predecessor !== null) {
      const pos = chars.indexOf(predecessor);
      index = pos < 0 ? 0 : pos + 1;
    }
    chars.splice(index, 0, ...newChars);
  }

  function makeInserted(text, edit) {
    const result = [];
    for (const ch of text) {
      result.push(makeChar(ch, edit));
    }
    return result;
  }

  let rev = 0;
  const buffer = new Map();
  let pending = [];
  let redo = [];

  function executeAck(event) {
    if (pending.length === 0) return;
    const edit = pending.shift();
    edit.status = 'executed';
    for (const t of edit.targets) t.targetConf += 1;
  }

  function executeRemote(event) {
    const confirmedSeq = visible('confirmed');
    const { targets, predecessor } = locateRange(confirmedSeq, event.at, event.remove);
    const edit = { id: null, status: 'executed', targets, inserted: [] };
    const inserted = makeInserted(event.text || '', edit);
    edit.inserted = inserted;
    for (const t of targets) {
      t.targetConf += 1;
      t.targetDraft += 1;
    }
    insertChars(inserted, predecessor);
  }

  function executeServer(event) {
    if (event.type === 'ack') executeAck(event);
    else if (event.type === 'remote') executeRemote(event);
  }

  function computeSplices(before, after) {
    const beforeSet = new Set(before);
    const separators = [];
    for (const c of after) if (beforeSet.has(c)) separators.push(c);
    const beforePos = new Map();
    for (let i = 0; i < before.length; i++) beforePos.set(before[i], i);
    const afterPos = new Map();
    for (let i = 0; i < after.length; i++) afterPos.set(after[i], i);
    const prefix = new Array(before.length + 1);
    prefix[0] = 0;
    for (let i = 0; i < before.length; i++) {
      prefix[i + 1] = prefix[i] + before[i].ch.length;
    }
    const splices = [];
    for (let g = 0; g <= separators.length; g++) {
      const bStart = g === 0 ? 0 : beforePos.get(separators[g - 1]) + 1;
      const bEnd = g < separators.length ? beforePos.get(separators[g]) : before.length;
      const aStart = g === 0 ? 0 : afterPos.get(separators[g - 1]) + 1;
      const aEnd = g < separators.length ? afterPos.get(separators[g]) : after.length;
      if (bStart === bEnd && aStart === aEnd) continue;
      const offset = prefix[bStart];
      const remove = prefix[bEnd] - prefix[bStart];
      let text = '';
      for (let i = aStart; i < aEnd; i++) text += after[i].ch;
      splices.push([offset, remove, text]);
    }
    return splices;
  }

  for (const event of events) {
    if (event.type === 'local') {
      const draftSeq = visible('draft');
      const { targets, predecessor } = locateRange(draftSeq, event.at, event.remove);
      const edit = { id: event.id, status: 'pending', targets, inserted: [] };
      const inserted = makeInserted(event.text || '', edit);
      edit.inserted = inserted;
      for (const t of targets) t.targetDraft += 1;
      insertChars(inserted, predecessor);
      pending.push(edit);
      for (const e of redo) e.status = 'discarded';
      redo = [];
    } else if (event.type === 'undo') {
      if (pending.length === 0) continue;
      const edit = pending.pop();
      edit.status = 'redo';
      for (const t of edit.targets) t.targetDraft -= 1;
      redo.push(edit);
    } else if (event.type === 'redo') {
      if (redo.length === 0) continue;
      const edit = redo.pop();
      edit.status = 'pending';
      for (const t of edit.targets) t.targetDraft += 1;
      pending.push(edit);
    } else if (event.type === 'remote' || event.type === 'ack') {
      const r = event.rev;
      if (r <= rev) continue;
      if (buffer.has(r)) continue;
      buffer.set(r, event);
      while (buffer.has(rev + 1)) {
        const next = buffer.get(rev + 1);
        buffer.delete(rev + 1);
        rev += 1;
        executeServer(next);
      }
    }
  }

  const confirmedSeq = visible('confirmed');
  const confirmed = confirmedSeq.map((c) => c.ch).join('');
  const draftSeq = visible('draft');
  const text = draftSeq.map((c) => c.ch).join('');

  const simCounts = new Array(nextCharId).fill(0);
  for (const c of chars) simCounts[c.id] = c.targetConf;
  const enabledPending = new Set();
  let simSeq = confirmedSeq;
  const pendingOut = [];
  for (const edit of pending) {
    for (const t of edit.targets) simCounts[t.id] += 1;
    enabledPending.add(edit);
    const nextSeq = [];
    for (const c of chars) {
      const o = c.origin;
      const originOk = o === null || o.status === 'executed' || enabledPending.has(o);
      if (originOk && simCounts[c.id] === 0) nextSeq.push(c);
    }
    pendingOut.push({ id: edit.id, splices: computeSplices(simSeq, nextSeq) });
    simSeq = nextSeq;
  }

  return { rev, confirmed, text, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(sessions.map(reconcile)) + '\n');
