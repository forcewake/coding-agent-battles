import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let confirmed = base;
  let rev = 0;
  const queue = [];
  const redo = [];
  let nextId = 1;

  const confirmedEdits = new Set();
  const draftEdits = new Set();
  const serverSeen = new Set();
  const buffered = new Map();

  let head = null;
  let tail = null;

  function appendNode(text, edit = null) {
    const node = { id: nextId++, text, edit, prev: null, next: null };
    if (tail === null) {
      head = tail = node;
    } else {
      tail.next = node;
      node.prev = tail;
      tail = node;
    }
    return node;
  }

  for (const codePoint of base) {
    appendNode(codePoint);
  }

  function visibleNodes(editSet) {
    const result = [];
    let node = head;
    while (node !== null) {
      if (node.edit === null || editSet.has(node.edit)) {
        let hidden = false;
        for (const edit of editSet) {
          if (edit.targets.has(node.id)) {
            hidden = true;
            break;
          }
        }
        if (!hidden) result.push(node);
      }
      node = node.next;
    }
    return result;
  }

  function textOf(nodes) {
    let text = '';
    for (const node of nodes) text += node.text;
    return text;
  }

  function predecessorAt(nodes, at) {
    let offset = 0;
    for (const node of nodes) {
      if (offset + node.text.length > at) break;
      offset += node.text.length;
      if (offset === at) {
        // Find the node itself by identity in the next pass.
      }
    }
    let previous = null;
    offset = 0;
    for (const node of nodes) {
      if (offset === at) break;
      previous = node;
      offset += node.text.length;
    }
    return previous;
  }

  function utf16Index(nodes, at) {
    let offset = 0;
    for (const node of nodes) {
      if (offset === at) return null;
      offset += node.text.length;
    }
    return null;
  }

  function predecessorAndTargets(nodes, at, remove) {
    let offset = 0;
    let predecessor = null;
    const targets = new Set();

    for (const node of nodes) {
      const start = offset;
      const end = start + node.text.length;
      if (start < at) predecessor = node;
      if (end > at && start < at + remove) targets.add(node.id);
      offset = end;
    }

    if (at === 0) predecessor = null;
    return { predecessor, targets };
  }

  function insertBlockAfter(predecessor, nodes) {
    if (nodes.length === 0) return;

    if (predecessor === null) {
      const oldHead = head;
      head = nodes[0];
      nodes[0].prev = null;
      for (let i = 0; i < nodes.length - 1; i++) {
        nodes[i].next = nodes[i + 1];
        nodes[i + 1].prev = nodes[i];
      }
      nodes[nodes.length - 1].next = oldHead;
      if (oldHead !== null) oldHead.prev = nodes[nodes.length - 1];
      else tail = nodes[nodes.length - 1];
      return;
    }

    const oldNext = predecessor.next;
    predecessor.next = nodes[0];
    nodes[0].prev = predecessor;
    for (let i = 0; i < nodes.length - 1; i++) {
      nodes[i].next = nodes[i + 1];
      nodes[i + 1].prev = nodes[i];
    }
    nodes[nodes.length - 1].next = oldNext;
    if (oldNext !== null) oldNext.prev = nodes[nodes.length - 1];
    else tail = nodes[nodes.length - 1];
  }

  function createLocalEdit(event) {
    const nodesBefore = visibleNodes(draftEdits);
    const { predecessor, targets } = predecessorAndTargets(nodesBefore, event.at, event.remove);
    const edit = {
      type: 'local',
      id: event.id,
      targets,
      text: event.text,
    };

    const inserted = [];
    for (const codePoint of event.text) {
      inserted.push({ id: nextId++, text: codePoint, edit, prev: null, next: null });
    }
    insertBlockAfter(predecessor, inserted);
    return edit;
  }

  function createRemoteEdit(event) {
    const nodesBefore = visibleNodes(confirmedEdits);
    const { predecessor, targets } = predecessorAndTargets(nodesBefore, event.at, event.remove);
    const edit = {
      type: 'remote',
      rev: event.rev,
      targets,
      text: event.text,
    };

    const inserted = [];
    for (const codePoint of event.text) {
      inserted.push({ id: nextId++, text: codePoint, edit, prev: null, next: null });
    }
    insertBlockAfter(predecessor, inserted);
    confirmedEdits.add(edit);
    draftEdits.add(edit);
  }

  function executeServerEvent(event) {
    if (event.type === 'remote') {
      createRemoteEdit(event);
    } else if (event.type === 'ack') {
      if (queue.length === 0 || queue[0].id !== event.id) {
        throw new Error('ACK ID does not match the first pending edit');
      }
      const edit = queue.shift();
      confirmedEdits.add(edit);
      draftEdits.add(edit);
    }
  }

  function drainServer() {
    while (buffered.has(rev + 1)) {
      rev += 1;
      const event = buffered.get(rev);
      buffered.delete(rev);
      executeServerEvent(event);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = createLocalEdit(event);
        queue.push(edit);
        draftEdits.add(edit);
        redo.length = 0;
        break;
      }
      case 'undo': {
        if (queue.length) {
          const edit = queue.pop();
          redo.push(edit);
          draftEdits.delete(edit);
        }
        break;
      }
      case 'redo': {
        if (redo.length) {
          const edit = redo.pop();
          queue.push(edit);
          draftEdits.add(edit);
        }
        break;
      }
      case 'remote':
      case 'ack': {
        if (event.rev <= rev) break;
        if (serverSeen.has(event.rev)) break;
        serverSeen.add(event.rev);
        buffered.set(event.rev, event);
        drainServer();
        break;
      }
    }
  }

  confirmed = textOf(visibleNodes(confirmedEdits));

  const enabled = new Set(confirmedEdits);
  const pending = [];

  for (const edit of queue) {
    const before = visibleNodes(enabled);
    enabled.add(edit);
    const after = visibleNodes(enabled);

    const beforeMap = new Map(before.map((node, index) => [node.id, index]));
    const afterMap = new Map(after.map((node, index) => [node.id, index]));
    const beforeIds = new Set(before.map(node => node.id));
    const afterIds = new Set(after.map(node => node.id));

    const common = new Set();
    for (const node of before) {
      if (afterIds.has(node.id)) common.add(node.id);
    }

    const splices = [];
    let beforeStart = 0;
    let afterStart = 0;

    for (let beforeIndex = 0; beforeIndex < before.length; beforeIndex++) {
      const beforeNode = before[beforeIndex];
      if (!common.has(beforeNode.id)) continue;

      const afterIndex = afterMap.get(beforeNode.id);
      const oldGap = before.slice(beforeStart, beforeIndex);
      const newGap = after.slice(afterStart, afterIndex);
      const oldText = textOf(oldGap);
      const newText = textOf(newGap);

      if (oldGap.length !== 0 || newGap.length !== 0) {
        let offset = 0;
        for (let i = 0; i < beforeStart; i++) offset += before[i].text.length;
        splices.push([offset, oldText.length, newText]);
      }

      beforeStart = beforeIndex + 1;
      afterStart = afterIndex + 1;
    }

    const oldGap = before.slice(beforeStart);
    const newGap = after.slice(afterStart);
    if (oldGap.length !== 0 || newGap.length !== 0) {
      let offset = 0;
      for (let i = 0; i < beforeStart; i++) offset += before[i].text.length;
      splices.push([offset, textOf(oldGap).length, textOf(newGap)]);
    }

    pending.push({ id: edit.id, splices });
  }

  const text = textOf(visibleNodes(draftEdits));

  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
