import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let head = null;
  let prev = null;
  for (const ch of Array.from(base)) {
    const n = { u: ch, prev: null, next: null, conf: 0, pend: 0, origin: null };
    if (prev) { prev.next = n; n.prev = prev; } else { head = n; }
    prev = n;
  }

  let rev = 0;
  const queue = [];
  const redo = [];
  const seenRevs = new Set();
  const buffer = new Map();

  const draftVisible = (n) =>
    n.conf === 0 && n.pend === 0 &&
    (n.origin === null || n.origin.state === 'pending');
  const confirmedVisible = (n) => n.conf === 0 && n.origin === null;

  function viewString(kind) {
    const vis = kind === 'draft' ? draftVisible : confirmedVisible;
    let s = '';
    for (let n = head; n !== null; n = n.next) if (vis(n)) s += n.u;
    return s;
  }

  function buildView(kind) {
    const vis = kind === 'draft' ? draftVisible : confirmedVisible;
    const list = [];
    let off = 0;
    for (let n = head; n !== null; n = n.next) {
      if (vis(n)) { n._off = off; off += n.u.length; list.push(n); }
    }
    return list;
  }

  function findIndex(view, at) {
    let lo = 0;
    let hi = view.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (view[mid]._off >= at) hi = mid; else lo = mid + 1;
    }
    return lo;
  }

  function insertAfter(anchor, text, edit) {
    let cur = anchor;
    for (const ch of Array.from(text)) {
      const n = { u: ch, prev: null, next: null, conf: 0, pend: 0, origin: edit };
      if (cur !== null) {
        n.prev = cur;
        n.next = cur.next;
        if (cur.next !== null) cur.next.prev = n;
        cur.next = n;
      } else {
        n.next = head;
        if (head !== null) head.prev = n;
        head = n;
      }
      cur = n;
      if (edit !== null) edit.inserted.push(n);
    }
  }

  function execute(ev) {
    if (ev.type === 'remote') {
      const view = buildView('confirmed');
      const idx = findIndex(view, ev.at);
      let covered = 0;
      for (let k = idx; k < view.length && covered < ev.remove; k++) {
        view[k].conf += 1;
        covered += view[k].u.length;
      }
      const anchor = ev.at > 0 ? view[idx - 1] : null;
      insertAfter(anchor, ev.text, null);
    } else {
      const e = queue.shift();
      if (!e) return;
      for (const t of e.targets) { t.pend -= 1; t.conf += 1; }
      for (const n of e.inserted) n.origin = null;
      e.state = 'acked';
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = buildView('draft');
        const idx = findIndex(view, event.at);
        const edit = { id: event.id, targets: [], inserted: [], state: 'pending', pos: -1 };
        let covered = 0;
        for (let k = idx; k < view.length && covered < event.remove; k++) {
          edit.targets.push(view[k]);
          view[k].pend += 1;
          covered += view[k].u.length;
        }
        const anchor = event.at > 0 ? view[idx - 1] : null;
        insertAfter(anchor, event.text, edit);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const e = queue.pop();
          e.state = 'undone';
          for (const t of e.targets) t.pend -= 1;
          redo.push(e);
        }
        break;
      case 'redo':
        if (redo.length) {
          const e = redo.pop();
          e.state = 'pending';
          for (const t of e.targets) t.pend += 1;
          queue.push(e);
        }
        break;
      case 'remote':
      case 'ack':
        if (seenRevs.has(event.rev)) break;
        seenRevs.add(event.rev);
        buffer.set(event.rev, event);
        for (;;) {
          const nxt = buffer.get(rev + 1);
          if (nxt === undefined) break;
          buffer.delete(rev + 1);
          rev += 1;
          execute(nxt);
        }
        break;
    }
  }

  const confirmed = viewString('confirmed');
  const text = viewString('draft');

  queue.forEach((e, i) => { e.pos = i; });
  for (let n = head; n !== null; n = n.next) n._min = Infinity;
  for (const e of queue) {
    for (const t of e.targets) if (e.pos < t._min) t._min = e.pos;
  }

  const pending = queue.map((e) => {
    const i = e.pos;
    const splices = [];
    let gap = null;
    let oldOff = 0;
    const flush = () => {
      if (gap !== null && (gap.old.length > 0 || gap.new.length > 0)) {
        splices.push([gap.at, gap.old.length, gap.new]);
      }
      gap = null;
    };
    for (let n = head; n !== null; n = n.next) {
      const originOkBefore = n.origin === null ||
        (n.origin.state === 'pending' && n.origin.pos < i);
      const originOkAfter = n.origin === null ||
        (n.origin.state === 'pending' && n.origin.pos <= i);
      const bv = n.conf === 0 && n._min >= i && originOkBefore;
      const av = n.conf === 0 && n._min > i && originOkAfter;
      if (bv && av) {
        flush();
      } else if (bv || av) {
        if (gap === null) gap = { at: oldOff, old: '', new: '' };
        if (bv) gap.old += n.u;
        if (av) gap.new += n.u;
      }
      if (bv) oldOff += n.u.length;
    }
    flush();
    return { id: e.id, splices };
  });

  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
