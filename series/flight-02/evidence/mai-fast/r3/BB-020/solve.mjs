import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let rev = 0;
  const queue = [];
  const redo = [];
  const seenRevisions = new Set();
  const revisions = new Map();

  let nextId = 0;
  let head = null;
  let tail = null;
  const confirmedVisible = new Set();
  let draftVisible = new Set();

  function makeNode(text) {
    const node = { id: String(nextId++), text, prev: null, next: null };
    return node;
  }

  function insertAfter(predecessor, text) {
    const ids = [];
    let first = null;
    let last = null;

    for (const ch of text) {
      const node = makeNode(ch);
      ids.push(node.id);
      if (!first) first = node;
      if (last) {
        last.next = node;
        node.prev = last;
      }
      last = node;
    }

    if (!first) return ids;

    let successor;
    if (predecessor) {
      successor = predecessor.next;
      predecessor.next = first;
      first.prev = predecessor;
    } else {
      successor = head;
      head = first;
      first.prev = null;
    }

    last.next = successor;
    if (successor) successor.prev = last;
    else tail = last;
    return ids;
  }

  for (const ch of base) {
    const node = makeNode(ch);
    if (!head) {
      head = node;
      tail = node;
    } else {
      tail.next = node;
      node.prev = tail;
      tail = node;
    }
    confirmedVisible.add(node.id);
  }
  draftVisible = new Set(confirmedVisible);

  function visibleNodes(view) {
    const result = [];
    for (let node = head; node; node = node.next) {
      if (view.has(node.id)) result.push(node);
    }
    return result;
  }

  function viewText(view) {
    let text = '';
    for (let node = head; node; node = node.next) {
      if (view.has(node.id)) text += node.text;
    }
    return text;
  }

  function rangeAt(view, at, remove) {
    const visible = visibleNodes(view);
    let predecessor = null;
    let cursor = 0;

    for (const node of visible) {
      if (cursor >= at) break;
      if (cursor + node.text.length <= at) {
        predecessor = node;
        cursor += node.text.length;
      } else {
        break;
      }
    }

    const targets = [];
    const end = at + remove;
    cursor = 0;
    for (const node of visible) {
      const start = cursor;
      const finish = cursor + node.text.length;
      if (finish > at && start < end) targets.push(node.id);
      cursor = finish;
    }

    return { predecessor, targets };
  }

  function recomputeDraft() {
    const next = new Set(confirmedVisible);
    for (const edit of queue) {
      for (const id of edit.targets) next.delete(id);
      for (const id of edit.insertions) next.add(id);
    }
    draftVisible = next;
  }

  function applyLocal(edit) {
    const range = rangeAt(draftVisible, edit.at, edit.remove);
    const insertions = insertAfter(range.predecessor, edit.text);
    queue.push({ id: edit.id, targets: range.targets, insertions });
    redo.length = 0;
    recomputeDraft();
  }

  function applyRemote(edit) {
    const range = rangeAt(confirmedVisible, edit.at, edit.remove);
    const insertions = insertAfter(range.predecessor, edit.text);
    for (const id of range.targets) confirmedVisible.delete(id);
    for (const id of insertions) confirmedVisible.add(id);
    recomputeDraft();
  }

  function applyAck(edit) {
    if (!queue.length || queue[0].id !== edit.id) return;
    const committed = queue.shift();
    for (const id of committed.targets) confirmedVisible.delete(id);
    for (const id of committed.insertions) confirmedVisible.add(id);
    recomputeDraft();
  }

  function executeServer(event) {
    if (event.type === 'remote') applyRemote(event);
    else applyAck(event);
  }

  function processServerEvent(event) {
    if (seenRevisions.has(event.rev)) return;
    seenRevisions.add(event.rev);
    revisions.set(event.rev, event);

    while (revisions.has(rev + 1)) {
      rev += 1;
      const next = revisions.get(rev);
      executeServer(next);
      revisions.delete(rev);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        applyLocal(event);
        break;
      case 'undo':
        if (queue.length) redo.push(queue.pop());
        recomputeDraft();
        break;
      case 'redo':
        if (redo.length) queue.push(redo.pop());
        recomputeDraft();
        break;
      case 'remote':
      case 'ack':
        processServerEvent(event);
        break;
    }
  }

  const pending = queue.map((edit) => {
    let before = new Set(confirmedVisible);
    for (const previous of queue) {
      if (previous === edit) break;
      for (const id of previous.targets) before.delete(id);
      for (const id of previous.insertions) before.add(id);
    }

    const after = new Set(before);
    for (const id of edit.targets) after.delete(id);
    for (const id of edit.insertions) after.add(id);

    const separators = new Set();
    for (const id of before) {
      if (after.has(id)) separators.add(id);
    }

    const splices = [];
    let beforeOffset = 0;
    let gapAt = 0;
    let oldGap = '';
    let newGap = '';

    for (let node = head; node; node = node.next) {
      if (separators.has(node.id)) {
        if (oldGap !== '' || newGap !== '') {
          splices.push([gapAt, oldGap.length, newGap]);
        }
        oldGap = '';
        newGap = '';
        if (before.has(node.id)) beforeOffset += node.text.length;
        gapAt = beforeOffset;
      } else {
        if (before.has(node.id)) {
          oldGap += node.text;
          beforeOffset += node.text.length;
        }
        if (after.has(node.id)) newGap += node.text;
      }
    }

    if (oldGap !== '' || newGap !== '') {
      splices.push([gapAt, oldGap.length, newGap]);
    }

    splices.sort((a, b) => b[0] - a[0]);
    return { id: edit.id, splices };
  });

  return {
    rev,
    confirmed: viewText(confirmedVisible),
    text: viewText(draftVisible),
    pending,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
