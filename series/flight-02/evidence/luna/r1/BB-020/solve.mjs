import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  const nodes = new Map(), children = new Map();
  let serial = 0;
  const root = -1;
  function addNode(ch, parent, owner) {
    const id = serial++;
    nodes.set(id, { id, ch, parent, owner });
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(id);
    return id;
  }
  let prev = root;
  for (const ch of base) prev = addNode(ch, prev, null);
  const edits = new Map(), queue = [], redo = [], confirmedSet = new Set(), buffered = new Map();
  let rev = 0;
  function orderedIds() {
    const out = [];
    function walk(parent) {
      const kids = children.get(parent) || [];
      for (let i = kids.length - 1; i >= 0; i--) {
        const id = kids[i];
        out.push(id);
        walk(id);
      }
    }
    walk(root);
    return out;
  }
  function view(enabled) {
    const hidden = new Set();
    for (const id of enabled) {
      const edit = edits.get(id);
      if (edit) for (const target of edit.targets) hidden.add(target);
    }
    return orderedIds().filter(id => {
      const node = nodes.get(id);
      return (node.owner === null || enabled.has(node.owner)) && !hidden.has(id);
    });
  }
  function measure(ids) {
    let text = '';
    const offsets = [0];
    for (const id of ids) {
      const ch = nodes.get(id).ch;
      text += ch;
      offsets.push(offsets[offsets.length - 1] + ch.length);
    }
    return { text, offsets };
  }
  function perform(event, enabled, owner) {
    const ids = view(enabled), offsets = measure(ids).offsets;
    let start = 0;
    while (start < offsets.length && offsets[start] < event.at) start++;
    const pred = start - 1;
    let end = start;
    while (end < offsets.length && offsets[end] < event.at + event.remove) end++;
    const targets = ids.slice(start, end);
    const anchor = pred < 0 ? root : ids[pred];
    const inserted = [];
    let parent = anchor;
    for (const ch of event.text) {
      parent = addNode(ch, parent, owner);
      inserted.push(parent);
    }
    if (owner !== null) edits.set(owner, { targets, inserted });
  }
  function execute(event) {
    if (event.type === 'remote') perform(event, confirmedSet, null);
    else {
      const item = queue.shift();
      if (item && item.id === event.id) confirmedSet.add(item.id);
    }
    rev++;
  }
  function drain() {
    while (buffered.has(rev + 1)) {
      const next = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      execute(next);
    }
  }
  for (const event of events) {
    if (event.type === 'local') {
      const enabled = new Set([...confirmedSet, ...queue.map(x => x.id)]);
      perform(event, enabled, event.id);
      queue.push({ id: event.id });
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (queue.length) redo.push(queue.pop());
    } else if (event.type === 'redo') {
      if (redo.length) queue.push(redo.pop());
    } else {
      if (event.rev > rev && !buffered.has(event.rev)) buffered.set(event.rev, event);
      drain();
    }
  }
  const confirmedView = view(confirmedSet);
  const confirmed = measure(confirmedView).text;
  const active = new Set(confirmedSet);
  let beforeIds = confirmedView;
  const pending = [];
  for (const item of queue) {
    active.add(item.id);
    const afterIds = view(active), beforeSet = new Set(beforeIds), afterSet = new Set(afterIds);
    const separators = afterIds.filter(id => beforeSet.has(id));
    const splices = [];
    let bi = 0, ai = 0, offset = 0;
    function emitGap(bend, aend) {
      const oldIds = beforeIds.slice(bi, bend), newIds = afterIds.slice(ai, aend);
      if (oldIds.length || newIds.length) {
        const oldPart = measure(oldIds), newPart = measure(newIds);
        splices.push([offset, oldPart.offsets[oldPart.offsets.length - 1], newPart.text]);
      }
      for (let i = bi; i < bend; i++) offset += nodes.get(beforeIds[i]).ch.length;
      bi = bend;
      ai = aend;
    }
    for (const separator of separators) {
      const bend = beforeIds.indexOf(separator, bi), aend = afterIds.indexOf(separator, ai);
      emitGap(bend, aend);
      offset += nodes.get(separator).ch.length;
      bi = bend + 1;
      ai = aend + 1;
    }
    emitGap(beforeIds.length, afterIds.length);
    pending.push({ id: item.id, splices });
    beforeIds = afterIds;
  }
  return { rev, confirmed, text: measure(beforeIds).text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
