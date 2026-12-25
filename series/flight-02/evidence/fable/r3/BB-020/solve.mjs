import { readFileSync } from 'node:fs';

const SERVER = 0;
const PENDING = 1;
const OFF = 2;

function reconcile({ base, events }) {
  // Every code point is one item in a single permanent order.
  // ins: the edit that inserted it (null for base); del: edits targeting it.
  const chars = [];
  for (const ch of base) chars.push({ ch, len: ch.length, ins: null, del: [] });

  let rev = 0;
  const pending = [];
  const redo = [];
  const buffer = new Map();

  const included = (edit, draft) => edit.state === SERVER || (draft && edit.state === PENDING);

  const visibleIn = (c, draft) => {
    if (c.ins !== null && !included(c.ins, draft)) return false;
    for (const edit of c.del) if (included(edit, draft)) return false;
    return true;
  };

  const applyEdit = (edit, at, remove, text, draft) => {
    const end = at + remove;
    let offset = 0;
    let pred = -1;
    const targets = [];
    for (let i = 0; i < chars.length; i++) {
      const c = chars[i];
      if (!visibleIn(c, draft)) continue;
      const start = offset;
      offset += c.len;
      if (offset <= at) pred = i;
      else if (start >= at && start < end) targets.push(c);
      else if (start >= end) break;
    }
    for (const c of targets) c.del.push(edit);
    const items = [];
    for (const ch of text) items.push({ ch, len: ch.length, ins: edit, del: [] });
    if (items.length) chars.splice(at === 0 || pred < 0 ? 0 : pred + 1, 0, ...items);
  };

  const execute = event => {
    if (event.type === 'remote') {
      applyEdit({ state: SERVER }, event.at, event.remove, event.text, false);
    } else if (pending.length && pending[0].id === event.id) {
      pending.shift().state = SERVER;
    }
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = { id: event.id, state: PENDING, order: 0 };
        applyEdit(edit, event.at, event.remove, event.text, true);
        pending.push(edit);
        for (const dead of redo) dead.state = OFF;
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length) {
          const edit = pending.pop();
          edit.state = OFF;
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          edit.state = PENDING;
          pending.push(edit);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffer.has(event.rev)) break;
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          const next = buffer.get(rev + 1);
          buffer.delete(rev + 1);
          execute(next);
          rev += 1;
        }
        break;
    }
  }

  // Stage k is confirmed plus the first k pending edits.
  // A character is visible at stage k when insAt < k and delAt >= k.
  pending.forEach((edit, index) => { edit.order = index; });
  const stageOf = edit =>
    edit.state === SERVER ? -1 : edit.state === PENDING ? edit.order : Infinity;
  for (const c of chars) {
    c.insAt = c.ins === null ? -1 : stageOf(c.ins);
    let delAt = Infinity;
    for (const edit of c.del) {
      const stage = stageOf(edit);
      if (stage < delAt) delAt = stage;
    }
    c.delAt = delAt;
  }
  const live = chars.filter(c => c.insAt !== Infinity);
  const viewAt = k => {
    let out = '';
    for (const c of live) if (c.insAt < k && c.delAt >= k) out += c.ch;
    return out;
  };

  const result = pending.map((edit, j) => {
    const splices = [];
    let offset = 0;
    let gapStart = 0;
    let oldLen = 0;
    let newText = '';
    for (const c of live) {
      const before = c.insAt < j && c.delAt >= j;
      const after = c.insAt < j + 1 && c.delAt >= j + 1;
      if (before && after) {
        if (oldLen > 0 || newText !== '') splices.push([gapStart, oldLen, newText]);
        offset += c.len;
        gapStart = offset;
        oldLen = 0;
        newText = '';
      } else if (before) {
        oldLen += c.len;
        offset += c.len;
      } else if (after) {
        newText += c.ch;
      }
    }
    if (oldLen > 0 || newText !== '') splices.push([gapStart, oldLen, newText]);
    return { id: edit.id, splices };
  });

  return { rev, confirmed: viewAt(0), text: viewAt(pending.length), pending: result };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
