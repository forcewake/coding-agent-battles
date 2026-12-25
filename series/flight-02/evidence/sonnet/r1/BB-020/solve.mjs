import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  // Every code point ever created, in permanent order, behind a sentinel.
  const head = { next: null };

  function insertAfter(prev, text, confirmed) {
    const created = [];
    for (const ch of text) {
      const node = { ch, confirmed, dead: false, next: prev.next };
      prev.next = node;
      prev = node;
      created.push(node);
    }
    return created;
  }

  function visibility(edits) {
    const added = new Set();
    const removed = new Set();
    for (const edit of edits) {
      for (const node of edit.inserted) added.add(node);
      for (const node of edit.targets) removed.add(node);
    }
    return (node) => (node.confirmed || added.has(node)) && !node.dead && !removed.has(node);
  }

  // Resolve an offset range against the view formed by `edits`.
  function locate(edits, at, remove) {
    const visible = visibility(edits);
    let offset = 0;
    let prev = head;
    const targets = [];
    for (let node = head.next; node && offset < at + remove; node = node.next) {
      if (!visible(node)) continue;
      if (offset < at) prev = node;
      else targets.push(node);
      offset += node.ch.length;
    }
    return { prev, targets };
  }

  function render(edits) {
    const visible = visibility(edits);
    let out = '';
    for (let node = head.next; node; node = node.next) {
      if (visible(node)) out += node.ch;
    }
    return out;
  }

  insertAfter(head, base, true);
  let rev = 0;
  const queue = [];
  const redo = [];
  const buffered = new Map();

  function execute(event) {
    if (event.type === 'ack') {
      const edit = queue.shift();
      for (const node of edit.inserted) node.confirmed = true;
      for (const node of edit.targets) node.dead = true;
    } else {
      const { prev, targets } = locate([], event.at, event.remove);
      for (const node of targets) node.dead = true;
      insertAfter(prev, event.text, true);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const { prev, targets } = locate(queue, event.at, event.remove);
        const inserted = insertAfter(prev, event.text, false);
        queue.push({ id: event.id, inserted, targets });
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) redo.push(queue.pop());
        break;
      case 'redo':
        if (redo.length) queue.push(redo.pop());
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          rev += 1;
          execute(buffered.get(rev));
          buffered.delete(rev);
        }
        break;
    }
  }

  const pending = queue.map((edit, index) => {
    const before = visibility(queue.slice(0, index));
    const after = visibility(queue.slice(0, index + 1));
    const splices = [];
    let offset = 0;
    let gap = null;
    const flush = () => {
      if (gap) splices.push(gap);
      gap = null;
    };
    for (let node = head.next; node; node = node.next) {
      const was = before(node);
      const is = after(node);
      if (was && is) {
        flush();
      } else if (was || is) {
        gap ??= [offset, 0, ''];
        if (was) gap[1] += node.ch.length;
        else gap[2] += node.ch;
      }
      if (was) offset += node.ch.length;
    }
    flush();
    return { id: edit.id, splices };
  });

  return { rev, confirmed: render([]), text: render(queue), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
