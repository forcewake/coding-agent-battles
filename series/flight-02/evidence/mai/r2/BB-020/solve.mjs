import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let nextNodeId = 0;
  let nextEditId = 0;
  const nodes = [...base].map(char => ({ id: nextNodeId++, char, creator: null }));
  const confirmedEdits = [];
  const queue = [];
  const redo = [];
  const seen = new Set();
  const buffered = new Map();
  let rev = 0;

  const activeSet = extra => new Set([...confirmedEdits, ...(extra ?? queue)].filter(Boolean));

  function visibleNodes(active) {
    const targeted = new Set();
    for (const edit of active) {
      for (const id of edit.targets) targeted.add(id);
    }
    return nodes.filter(node =>
      (node.creator === null || active.has(node.creator)) && !targeted.has(node.id));
  }

  function view(active = activeSet()) {
    return visibleNodes(active).map(node => node.char).join('');
  }

  function resolve(active, at, remove) {
    const visible = visibleNodes(active);
    let units = 0;
    let startIndex = visible.length;
    let endIndex = visible.length;
    for (let i = 0; i < visible.length; i += 1) {
      if (startIndex === visible.length && units === at) startIndex = i;
      units += visible[i].char.length;
      if (startIndex !== visible.length && units === at + remove) {
        endIndex = i + 1;
        break;
      }
    }
    if (at === units && startIndex === visible.length) startIndex = visible.length;
    if (remove === 0) endIndex = startIndex;
    const selected = visible.slice(startIndex, endIndex);
    const anchor = startIndex === 0 ? null : visible[startIndex - 1].id;
    return { visible, selected, anchor };
  }

  function createEdit(event, active, label) {
    const { selected, anchor } = resolve(active, event.at, event.remove);
    const edit = {
      serial: nextEditId++,
      label,
      id: event.id,
      targets: new Set(selected.map(node => node.id)),
    };
    const insertionIndex = anchor === null
      ? 0
      : nodes.findIndex(node => node.id === anchor) + 1;
    const inserted = [...event.text].map(char => ({ id: nextNodeId++, char, creator: edit }));
    nodes.splice(insertionIndex, 0, ...inserted);
    return edit;
  }

  function executeRemote(event) {
    if (event.type === 'remote') {
      const edit = createEdit(event, new Set(confirmedEdits), 'remote');
      confirmedEdits.push(edit);
      return;
    }
    const edit = queue.shift();
    if (edit?.id !== event.id) throw new Error('ack does not match the first pending edit');
    confirmedEdits.push(edit);
  }

  function drain() {
    while (buffered.has(rev + 1)) {
      rev += 1;
      executeRemote(buffered.get(rev));
      buffered.delete(rev);
    }
  }

  for (const event of events) {
    if (event.type === 'local') {
      const edit = createEdit(event, activeSet(), 'local');
      edit.id = event.id;
      queue.push(edit);
      redo.length = 0;
      continue;
    }
    if (event.type === 'undo') {
      if (queue.length) redo.push(queue.pop());
      continue;
    }
    if (event.type === 'redo') {
      if (redo.length) queue.push(redo.pop());
      continue;
    }
    if (seen.has(event.rev)) continue;
    seen.add(event.rev);
    if (event.rev <= rev) continue;
    buffered.set(event.rev, event);
    drain();
  }

  function gapSplice(before, after, edit) {
    const beforeSet = new Set(before.map(node => node.id));
    const common = after.filter(node => beforeSet.has(node.id));
    const afterPositions = new Map(after.map((node, index) => [node.id, index]));
    const beforePositions = new Map(before.map((node, index) => [node.id, index]));
    const splices = [];
    let beforeStart = 0;
    let afterStart = 0;
    let offset = 0;
    const emit = (beforeEnd, afterEnd) => {
      const oldPart = before.slice(beforeStart, beforeEnd);
      const newPart = after.slice(afterStart, afterEnd);
      if (oldPart.length || newPart.length) {
        splices.push([
          offset,
          oldPart.reduce((sum, node) => sum + node.char.length, 0),
          newPart.map(node => node.char).join(''),
        ]);
      }
    };

    for (const separator of common) {
      const beforeEnd = beforePositions.get(separator.id);
      const afterEnd = afterPositions.get(separator.id);
      emit(beforeEnd, afterEnd);
      offset += before.slice(beforeStart, beforeEnd).reduce(
        (sum, node) => sum + node.char.length, 0);
      offset += separator.char.length;
      beforeStart = beforeEnd + 1;
      afterStart = afterEnd + 1;
    }
    emit(before.length, after.length);
    return splices;
  }

  const pending = [];
  const uploadActive = new Set(confirmedEdits);
  for (const edit of queue) {
    const before = visibleNodes(uploadActive);
    uploadActive.add(edit);
    const after = visibleNodes(uploadActive);
    pending.push({ id: edit.id, splices: gapSplice(before, after, edit) });
  }

  return {
    rev,
    confirmed: view(new Set(confirmedEdits)),
    text: view(activeSet()),
    pending,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
