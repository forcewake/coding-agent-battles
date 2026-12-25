import { readFileSync } from 'node:fs';

// Every code point ever inserted keeps one node, in its permanent order.
// `committed` and `deleted` describe the confirmed text. `shown` and `hidden`
// are scratch flags describing confirmed plus some prefix of the pending queue.
const createNode = (char, committed) =>
  ({ char, committed, deleted: false, shown: committed, hidden: false });

const inConfirmed = node => node.committed && !node.deleted;
const inView = node => node.shown && !node.hidden;

function reset(nodes) {
  for (const node of nodes) {
    node.shown = node.committed;
    node.hidden = node.deleted;
  }
}

function enable(edit) {
  for (const node of edit.inserted) node.shown = true;
  for (const node of edit.targets) node.hidden = true;
}

function commit(edit) {
  for (const node of edit.inserted) node.committed = true;
  for (const node of edit.targets) node.deleted = true;
}

/** Resolve a range edit against a view and place its characters. */
function place(nodes, visible, { at, remove, text }) {
  const targets = [];
  let offset = 0;
  let insertAt = 0;
  for (let index = 0; index < nodes.length && offset < at + remove + 1; index++) {
    const node = nodes[index];
    if (!visible(node)) continue;
    if (offset >= at && offset < at + remove) targets.push(node);
    offset += node.char.length;
    if (offset === at) insertAt = index + 1;
  }
  const inserted = Array.from(text, char => createNode(char, false));
  nodes.splice(insertAt, 0, ...inserted);
  return { inserted, targets };
}

const read = (nodes, visible) => nodes.filter(visible).map(node => node.char).join('');

/** Splices turning the current view into the view with `edit` enabled. */
function upload(nodes, edit) {
  const before = nodes.map(inView);
  enable(edit);
  const splices = [];
  let offset = 0;
  let start = 0;
  let removed = 0;
  let added = '';
  const close = () => {
    if (removed || added) splices.push([start, removed, added]);
    removed = 0;
    added = '';
  };
  nodes.forEach((node, index) => {
    const was = before[index];
    const is = inView(node);
    if (was && is) {
      close();
      offset += node.char.length;
      start = offset;
      return;
    }
    if (was) {
      removed += node.char.length;
      offset += node.char.length;
    }
    if (is) added += node.char;
  });
  close();
  return splices;
}

function reconcile({ base, events }) {
  const nodes = Array.from(base, char => createNode(char, true));
  let rev = 0;
  const buffered = new Map();
  const queue = [];
  const redo = [];

  const draft = () => {
    reset(nodes);
    for (const edit of queue) enable(edit);
  };
  const execute = event => {
    if (event.type === 'ack') {
      commit(queue.shift());
    } else {
      commit(place(nodes, inConfirmed, event));
    }
  };

  for (const event of events) {
    switch (event.type) {
      case 'local':
        draft();
        queue.push({ id: event.id, ...place(nodes, inView, event) });
        redo.length = 0;
        break;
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

  const confirmed = read(nodes, inConfirmed);
  draft();
  const text = read(nodes, inView);
  reset(nodes);
  const pending = queue.map(edit => ({ id: edit.id, splices: upload(nodes, edit) }));
  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
