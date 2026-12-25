import { readFileSync } from 'node:fs';

const width = node => node.text.length;
const textOf = nodes => nodes.map(node => node.text).join('');

function reconcile({ base, events }) {
  const order = Array.from(base, text => ({ text, origin: null, targetedBy: new Set() }));
  const committed = new Set();
  const active = new Set();
  const queue = [];
  const redo = [];
  const buffered = new Map();
  let rev = 0;

  function view(includePending) {
    return order.filter(node => {
      const available = node.origin === null || committed.has(node.origin)
        || (includePending && active.has(node.origin));
      if (!available) return false;
      for (const edit of node.targetedBy) {
        if (committed.has(edit) || (includePending && active.has(edit))) return false;
      }
      return true;
    });
  }

  function insertAndTarget(edit, nodes) {
    let units = 0;
    let start = 0;
    while (start < nodes.length && units < edit.at) {
      units += width(nodes[start]);
      start += 1;
    }
    const predecessor = start === 0 ? null : nodes[start - 1];
    let end = start;
    while (end < nodes.length && units < edit.at + edit.remove) {
      units += width(nodes[end]);
      end += 1;
    }
    edit.targets = nodes.slice(start, end);
    for (const node of edit.targets) node.targetedBy.add(edit);

    edit.nodes = Array.from(edit.text, text => ({ text, origin: edit, targetedBy: new Set() }));
    if (!edit.nodes.length) return;
    const position = predecessor === null ? 0 : order.indexOf(predecessor) + 1;
    order.splice(position, 0, ...edit.nodes);
  }

  function execute(event) {
    if (event.type === 'remote') {
      const edit = {
        type: 'remote', at: event.at, remove: event.remove, text: event.text,
        targets: [], nodes: [],
      };
      insertAndTarget(edit, view(false));
      committed.add(edit);
      rev = event.rev;
      return;
    }

    const edit = queue.shift();
    active.delete(edit);
    committed.add(edit);
    rev = event.rev;
  }

  function arrive(event) {
    if (event.rev <= rev || buffered.has(event.rev)) return;
    buffered.set(event.rev, event);
    while (buffered.has(rev + 1)) {
      const next = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      execute(next);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = {
          id: event.id, at: event.at, remove: event.remove, text: event.text,
          targets: [], nodes: [],
        };
        insertAndTarget(edit, view(true));
        queue.push(edit);
        active.add(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          active.delete(edit);
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          queue.push(edit);
          active.add(edit);
        }
        break;
      case 'remote':
      case 'ack':
        arrive(event);
        break;
    }
  }

  const confirmedNodes = view(false);
  const finalNodes = view(true);
  const pending = [];
  active.clear();
  for (const edit of queue) {
    const before = view(true);
    active.add(edit);
    const after = view(true);
    const afterSet = new Set(after);
    const beforeSet = new Set(before);
    const separators = before.filter(node => afterSet.has(node));
    const splices = [];
    let oldIndex = 0;
    let newIndex = 0;
    let offset = 0;

    for (const separator of [...separators, null]) {
      const oldGap = [];
      const newGap = [];
      while (oldIndex < before.length && before[oldIndex] !== separator) {
        oldGap.push(before[oldIndex++]);
      }
      while (newIndex < after.length && after[newIndex] !== separator) {
        newGap.push(after[newIndex++]);
      }
      const remove = oldGap.reduce((sum, node) => sum + width(node), 0);
      if (oldGap.length || newGap.length) {
        splices.push([offset, remove, textOf(newGap)]);
      }
      offset += remove;
      if (separator !== null) {
        offset += width(separator);
        oldIndex += 1;
        newIndex += 1;
      }
    }
    pending.push({ id: edit.id, splices });
  }

  return {
    rev,
    confirmed: textOf(confirmedNodes),
    text: textOf(finalNodes),
    pending,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
