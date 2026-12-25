import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let rev = 0;
  const seenRevisions = new Set();
  const buffered = new Map();

  const queue = [];
  const redo = [];
  const gapMap = new Map();
  let nextNodeId = 0;

  const baseNodes = [];
  for (const codePoint of Array.from(base)) {
    baseNodes.push({
      id: `b${nextNodeId++}`,
      text: codePoint,
      insertedBy: null,
    });
  }

  function prependGap(predecessorId, block) {
    const key = predecessorId == null ? '__start__' : predecessorId;
    const blocks = gapMap.get(key);
    if (blocks) blocks.unshift(block);
    else gapMap.set(key, [block]);
  }

  function insertText(predecessorId, text) {
    const editNodes = [];
    for (const codePoint of Array.from(text)) {
      editNodes.push({
        id: `i${nextNodeId++}`,
        text: codePoint,
        insertedBy: null,
      });
    }
    prependGap(predecessorId, editNodes);
    return editNodes;
  }

  function emitGap(predecessorId, output) {
    const key = predecessorId == null ? '__start__' : predecessorId;
    const blocks = gapMap.get(key);
    if (!blocks) return;
    for (const block of blocks) {
      for (const node of block) {
        output.push(node);
        emitGap(node.id, output);
      }
    }
  }

  function permanentOrder() {
    const output = [];
    emitGap(null, output);
    for (const node of baseNodes) {
      output.push(node);
      emitGap(node.id, output);
    }
    return output;
  }

  const serverEdits = [];
  const localEdits = [];

  function visible(order, enabled) {
    const result = [];
    for (const node of order) {
      if (node.insertedBy != null && !enabled.has(node.insertedBy)) {
        continue;
      }

      let hidden = false;
      for (const edit of enabled) {
        if (edit.targets.has(node.id)) {
          hidden = true;
          break;
        }
      }
      if (!hidden) result.push(node);
    }
    return result;
  }

  function confirmedEnabled() {
    const enabled = new Set();
    for (const edit of serverEdits) {
      if (edit.confirmed) enabled.add(edit);
    }
    for (const edit of localEdits) {
      if (edit.confirmed) enabled.add(edit);
    }
    return enabled;
  }

  function draftEnabled() {
    const enabled = new Set();
    for (const edit of serverEdits) {
      if (edit.draft) enabled.add(edit);
    }
    for (const edit of localEdits) {
      if (edit.draft) enabled.add(edit);
    }
    return enabled;
  }

  function predecessorBefore(nodes, at) {
    if (at === 0) return null;
    let offset = 0;
    let predecessor = null;
    for (const node of nodes) {
      const end = offset + node.text.length;
      if (end <= at) predecessor = node.id;
      else break;
      offset = end;
    }
    return predecessor;
  }

  function targetNodes(nodes, at, remove) {
    if (remove === 0) return new Set();
    const targets = new Set();
    let offset = 0;
    for (const node of nodes) {
      const end = offset + node.text.length;
      if (end > at && offset < at + remove) targets.add(node.id);
      if (offset >= at + remove) break;
      offset = end;
    }
    return targets;
  }

  function createLocalEdit(event) {
    const before = visible(permanentOrder(), draftEnabled());
    const targets = targetNodes(before, event.at, event.remove);
    const predecessor = predecessorBefore(before, event.at);

    const edit = {
      id: event.id,
      kind: 'local',
      targets,
      inserted: [],
      confirmed: false,
      draft: true,
    };
    const nodes = insertText(predecessor, event.text);
    edit.inserted = nodes.map(node => node.id);
    for (const node of nodes) node.insertedBy = edit;

    localEdits.push(edit);
    queue.push(edit);
    redo.length = 0;
  }

  function createRemoteEdit(event) {
    const before = visible(permanentOrder(), confirmedEnabled());
    const targets = targetNodes(before, event.at, event.remove);
    const predecessor = predecessorBefore(before, event.at);

    const edit = {
      kind: 'remote',
      targets,
      inserted: [],
      confirmed: true,
      draft: true,
    };
    const nodes = insertText(predecessor, event.text);
    edit.inserted = nodes.map(node => node.id);
    for (const node of nodes) node.insertedBy = edit;

    serverEdits.push(edit);
  }

  function executeServerEvent(event) {
    rev += 1;
    if (event.type === 'remote') {
      createRemoteEdit(event);
      return;
    }

    if (queue.length === 0 || queue[0].id !== event.id) return;
    const edit = queue.shift();
    edit.confirmed = true;
  }

  function receiveServerEvent(event) {
    const eventRev = event.rev;
    if (eventRev <= rev || seenRevisions.has(eventRev)) return;
    seenRevisions.add(eventRev);
    buffered.set(eventRev, event);

    while (buffered.has(rev + 1)) {
      const nextRev = rev + 1;
      const nextEvent = buffered.get(nextRev);
      buffered.delete(nextRev);
      executeServerEvent(nextEvent);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        createLocalEdit(event);
        break;
      case 'undo':
        if (queue.length > 0) {
          const edit = queue.pop();
          edit.draft = false;
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length > 0) {
          const edit = redo.pop();
          edit.draft = true;
          queue.push(edit);
        }
        break;
      case 'remote':
      case 'ack':
        receiveServerEvent(event);
        break;
    }
  }

  const confirmedNodes = visible(permanentOrder(), confirmedEnabled());
  const draftNodes = visible(permanentOrder(), draftEnabled());

  const confirmedText = confirmedNodes.map(node => node.text).join('');
  const text = draftNodes.map(node => node.text).join('');

  function computePendingSplices() {
    const permanent = permanentOrder();
    const finalConfirmed = confirmedEnabled();
    const splicesByEdit = [];

    for (let i = 0; i < queue.length; i++) {
      const beforeSet = new Set(finalConfirmed);
      for (let j = 0; j < i; j++) beforeSet.add(queue[j]);

      const afterSet = new Set(beforeSet);
      afterSet.add(queue[i]);

      const beforeNodes = visible(permanent, beforeSet);
      const afterNodes = visible(permanent, afterSet);

      const afterIds = new Set(afterNodes.map(node => node.id));
      const separators = beforeNodes.filter(node => afterIds.has(node.id));

      const splices = [];
      let oldCursor = 0;
      let newCursor = 0;

      function nodeOffset(nodes, index) {
        let offset = 0;
        for (let k = 0; k < index; k++) offset += nodes[k].text.length;
        return offset;
      }

      for (let s = 0; s <= separators.length; s++) {
        let oldSeparatorIndex = beforeNodes.length;
        let newSeparatorIndex = afterNodes.length;

        if (s < separators.length) {
          const separatorId = separators[s].id;
          for (let k = oldCursor; k < beforeNodes.length; k++) {
            if (beforeNodes[k].id === separatorId) {
              oldSeparatorIndex = k;
              break;
            }
          }
          for (let k = newCursor; k < afterNodes.length; k++) {
            if (afterNodes[k].id === separatorId) {
              newSeparatorIndex = k;
              break;
            }
          }
        }

        const oldGap = beforeNodes.slice(oldCursor, oldSeparatorIndex);
        const newGap = afterNodes.slice(newCursor, newSeparatorIndex);

        if (oldGap.length > 0 || newGap.length > 0) {
          const at = nodeOffset(beforeNodes, oldCursor);
          const remove = nodeOffset(oldGap, oldGap.length);
          const replacement = newGap.map(node => node.text).join('');
          splices.push([at, remove, replacement]);
        }

        if (s < separators.length) {
          oldCursor = oldSeparatorIndex + 1;
          newCursor = newSeparatorIndex + 1;
        }
      }

      splices.sort((a, b) => a[0] - b[0] || a[1] - b[1]
                    || (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0));
      splicesByEdit.push(splices);
    }

    return splicesByEdit;
  }

  const pendingSplicesList = computePendingSplices();

  return {
    rev,
    confirmed: confirmedText,
    text,
    pending: queue.map((edit, index) => ({
      id: edit.id,
      splices: pendingSplicesList[index],
    })),
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
