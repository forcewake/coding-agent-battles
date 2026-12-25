import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let nextId = 0;
  const nodes = Array.from(base, text => ({ id: nextId++, text, owner: null }));
  const server = new Set();
  const pending = [];
  const redo = [];
  const buffered = new Map();
  let rev = 0;

  function included(extra = []) {
    const edits = new Set(server);
    for (const edit of extra) edits.add(edit);
    return edits;
  }

  function visible(edits) {
    const hidden = new Set();
    for (const edit of edits) {
      for (const id of edit.targets) hidden.add(id);
    }
    return nodes.filter(node =>
      (node.owner === null || edits.has(node.owner)) && !hidden.has(node.id));
  }

  function textOf(view) {
    return view.map(node => node.text).join('');
  }

  function positionOf(node) {
    return nodes.findIndex(candidate => candidate.id === node.id);
  }

  function makeEdit(event, edits) {
    const view = visible(edits);
    const targets = new Set();
    let offset = 0;
    let predecessor = null;
    for (const node of view) {
      if (offset < event.at) predecessor = node;
      if (offset >= event.at && offset < event.at + event.remove) targets.add(node.id);
      offset += node.text.length;
    }
    const edit = { id: event.id, targets, inserted: [], source: event };
    const inserted = Array.from(event.text, text => ({
      id: nextId++, text, owner: edit,
    }));
    edit.inserted = inserted;
    const insertion = predecessor === null ? 0 : positionOf(predecessor) + 1;
    nodes.splice(insertion, 0, ...inserted);
    return edit;
  }

  function executeRemote(event) {
    const edit = makeEdit(event, server);
    server.add(edit);
  }

  function drain() {
    while (buffered.has(rev + 1)) {
      const event = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      rev += 1;
      if (event.type === 'remote') {
        executeRemote(event);
      } else {
        const edit = pending.shift();
        server.add(edit);
      }
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = makeEdit(event, included(pending));
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length) pending.push(redo.pop());
        break;
      case 'remote':
      case 'ack':
        if (event.rev > rev && !buffered.has(event.rev)) buffered.set(event.rev, event);
        drain();
        break;
    }
  }

  function splicesFor(edit, beforeEdits) {
    const afterEdits = new Set(beforeEdits);
    afterEdits.add(edit);
    const before = visible(beforeEdits);
    const after = visible(afterEdits);
    const beforeIds = new Set(before.map(node => node.id));
    const common = after.filter(node => beforeIds.has(node.id));
    const result = [];
    let beforePosition = 0;
    let afterPosition = 0;
    let offset = 0;

    for (const separator of common) {
      const oldGap = [];
      const newGap = [];
      while (before[beforePosition].id !== separator.id) {
        oldGap.push(before[beforePosition++]);
      }
      while (after[afterPosition].id !== separator.id) {
        newGap.push(after[afterPosition++]);
      }
      const removed = oldGap.reduce((sum, node) => sum + node.text.length, 0);
      const replacement = newGap.map(node => node.text).join('');
      if (removed || replacement) result.push([offset, removed, replacement]);
      offset += removed + separator.text.length;
      beforePosition += 1;
      afterPosition += 1;
    }

    const oldGap = before.slice(beforePosition);
    const newGap = after.slice(afterPosition);
    const removed = oldGap.reduce((sum, node) => sum + node.text.length, 0);
    const replacement = newGap.map(node => node.text).join('');
    if (removed || replacement) result.push([offset, removed, replacement]);
    return result;
  }

  const reportEdits = new Set(server);
  const pendingReport = pending.map(edit => {
    const splices = splicesFor(edit, reportEdits);
    reportEdits.add(edit);
    return { id: edit.id, splices };
  });

  return {
    rev,
    confirmed: textOf(visible(server)),
    text: textOf(visible(reportEdits)),
    pending: pendingReport,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
