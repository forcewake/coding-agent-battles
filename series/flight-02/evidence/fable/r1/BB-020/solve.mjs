import { readFileSync } from 'node:fs';

const CONFIRMED = 0;
const PENDING = 1;
const UNDONE = 2;
const DEAD = 3;

function reconcile({ base, events }) {
  // Global, permanently ordered sequence of code points.
  const seq = [];
  for (const s of base ?? '') seq.push({ s, by: null, hits: [] });

  let rev = 0;
  const queue = [];
  const redo = [];
  const buffered = new Map();

  const shownConfirmed = (c) =>
    (c.by === null || c.by.state === CONFIRMED) &&
    !c.hits.some((e) => e.state === CONFIRMED);
  const shownDraft = (c) =>
    (c.by === null || c.by.state <= PENDING) &&
    !c.hits.some((e) => e.state <= PENDING);

  // Apply a range replacement against a view; records targets and placement.
  function edit(edit, visible, at, remove, text) {
    const end = at + remove;
    let offset = 0;
    let insertAt = 0;
    for (let i = 0; i < seq.length; i++) {
      const c = seq[i];
      if (!visible(c)) continue;
      if (offset >= end && offset >= at) break;
      if (offset < at) insertAt = i + 1;
      else if (offset < end) c.hits.push(edit);
      offset += c.s.length;
    }
    const fresh = [];
    for (const s of text ?? '') fresh.push({ s, by: edit, hits: [] });
    if (fresh.length) seq.splice(insertAt, 0, ...fresh);
  }

  function execute(event) {
    if (event.type === 'remote') {
      const e = { state: CONFIRMED };
      edit(e, shownConfirmed, event.at, event.remove, event.text);
    } else if (queue.length && queue[0].id === event.id) {
      queue.shift().state = CONFIRMED;
    }
  }

  for (const event of events ?? []) {
    switch (event.type) {
      case 'local': {
        const e = { id: event.id, state: PENDING };
        edit(e, shownDraft, event.at, event.remove, event.text);
        queue.push(e);
        for (const old of redo) old.state = DEAD;
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const e = queue.pop();
          e.state = UNDONE;
          redo.push(e);
        }
        break;
      case 'redo':
        if (redo.length) {
          const e = redo.pop();
          e.state = PENDING;
          queue.push(e);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          const next = buffered.get(rev + 1);
          buffered.delete(rev + 1);
          rev += 1;
          execute(next);
        }
        break;
    }
  }

  let confirmed = '';
  let text = '';
  for (const c of seq) {
    if (shownConfirmed(c)) confirmed += c.s;
    if (shownDraft(c)) text += c.s;
  }

  // Rank edits: confirmed are always included, pending by queue position.
  const rank = new Map();
  queue.forEach((e, i) => rank.set(e, i));
  const rankOf = (e) => {
    if (e === null || e.state === CONFIRMED) return -1;
    const r = rank.get(e);
    return r === undefined ? Infinity : r;
  };
  const marks = seq.map((c) => {
    let hide = Infinity;
    for (const e of c.hits) {
      const r = rankOf(e);
      if (r < hide) hide = r;
    }
    return { s: c.s, show: rankOf(c.by), hide };
  });

  const pending = queue.map((e, i) => {
    const splices = [];
    let offset = 0;
    let gapAt = 0;
    let oldLen = 0;
    let fresh = '';
    const flush = () => {
      if (oldLen || fresh.length) splices.push([gapAt, oldLen, fresh]);
    };
    for (const m of marks) {
      const before = m.show <= i - 1 && m.hide > i - 1;
      const after = m.show <= i && m.hide > i;
      if (before && after) {
        flush();
        offset += m.s.length;
        gapAt = offset;
        oldLen = 0;
        fresh = '';
      } else if (before) {
        oldLen += m.s.length;
        offset += m.s.length;
      } else if (after) {
        fresh += m.s;
      }
    }
    flush();
    return { id: e.id, splices };
  });

  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
