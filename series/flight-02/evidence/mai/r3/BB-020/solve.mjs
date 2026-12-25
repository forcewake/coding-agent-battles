import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let serial = 0;
  const nodes = [...base].map(char => ({ char, id: serial++, owner: null }));
  const pending = [];
  const redo = [];
  const committed = [];
  const buffered = new Map();
  let rev = 0;

  const activeSet = extra => {
    const active = new Set(committed);
    for (const edit of pending) active.add(edit);
    if (extra) active.add(extra);
    return active;
  };

  const visible = active => {
    const hidden = new Set();
    for (const edit of active) for (const node of edit.targets) hidden.add(node);
    return nodes.filter(node => (!node.owner || active.has(node.owner)) && !hidden.has(node));
  };

  const textOf = list => list.map(node => node.char).join('');
  const makeEdit = (view, event) => {
    let offset = 0;
    let startIndex = 0;
    while (startIndex < view.length && offset < event.at) {
      offset += view[startIndex].char.length;
      startIndex++;
    }
    const targets = [];
    let end = offset;
    let endIndex = startIndex;
    while (end < event.at + event.remove) {
      targets.push(view[endIndex]);
      end += view[endIndex].char.length;
      endIndex++;
    }

    const edit = { id: event.id ?? '', targets, inserted: [] };
    for (const char of event.text) {
      edit.inserted.push({ char, id: serial++, owner: edit });
    }
    const predecessor = event.at === 0 ? null : view[startIndex - 1];
    const insertAt = predecessor === null ? 0 : nodes.indexOf(predecessor) + 1;
    nodes.splice(insertAt, 0, ...edit.inserted);
    return edit;
  };

  const executeServer = event => {
    if (event.type === 'ack') {
      const edit = pending.shift();
      if (!edit || edit.id !== event.id) throw new Error('invalid ack');
      committed.push(edit);
    } else {
      const view = visible(new Set(committed));
      committed.push(makeEdit(view, event));
    }
  };

  const drainServer = () => {
    while (buffered.has(rev + 1)) {
      const event = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      executeServer(event);
      rev++;
    }
  };

  for (const event of events) {
    if (event.type === 'local') {
      pending.push(makeEdit(visible(activeSet()), event));
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (pending.length) redo.push(pending.pop());
    } else if (event.type === 'redo') {
      if (redo.length) pending.push(redo.pop());
    } else if (event.rev > rev && !buffered.has(event.rev)) {
      buffered.set(event.rev, event);
      drainServer();
    }
  }

  const finalConfirmed = textOf(visible(new Set(committed)));
  const finalText = textOf(visible(activeSet()));
  const spliceReports = [];
  let enabled = new Set(committed);
  for (const edit of pending) {
    const before = visible(enabled);
    const afterSet = new Set(enabled);
    afterSet.add(edit);
    const after = visible(afterSet);
    const afterIds = new Set(after.map(node => node.id));
    const separators = before.filter(node => afterIds.has(node.id));

    const splices = [];
    let oldIndex = 0;
    let newIndex = 0;
    let offset = 0;
    for (const separator of separators) {
      const oldPart = [];
      while (oldIndex < before.length && before[oldIndex].id !== separator.id) {
        oldPart.push(before[oldIndex++]);
      }
      const newPart = [];
      while (newIndex < after.length && after[newIndex].id !== separator.id) {
        newPart.push(after[newIndex++]);
      }
      const oldText = textOf(oldPart);
      const newText = textOf(newPart);
      if (oldText.length || newText.length) splices.push([offset, oldText.length, newText]);
      offset += oldText.length + separator.char.length;
      oldIndex++;
      newIndex++;
    }
    const oldText = textOf(before.slice(oldIndex));
    const newText = textOf(after.slice(newIndex));
    if (oldText.length || newText.length) splices.push([offset, oldText.length, newText]);
    spliceReports.push({ id: edit.id, splices });
    enabled = afterSet;
  }

  return { rev, confirmed: finalConfirmed, text: finalText, pending: spliceReports };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
