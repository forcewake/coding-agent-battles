import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let head = null;
  let tail = null;
  let rev = 0;
  const pending = [];
  const redo = [];
  const buffer = new Map();

  function makeNode(ch, origin) {
    return {
      ch,
      prev: null,
      next: null,
      origin,
      originDraft: false,
      originConfirmed: false,
      draftBlockers: 0,
      confirmedBlockers: 0,
      blockers: [],
    };
  }

  function appendNode(node) {
    node.prev = tail;
    node.next = null;
    if (tail) tail.next = node;
    else head = node;
    tail = node;
  }

  for (const ch of Array.from(base)) {
    const node = makeNode(ch, null);
    node.originDraft = true;
    node.originConfirmed = true;
    appendNode(node);
  }

  function insertAfter(pred, nodes) {
    if (!nodes.length) return;
    for (let i = 0; i < nodes.length - 1; i++) {
      nodes[i].next = nodes[i + 1];
      nodes[i + 1].prev = nodes[i];
    }
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    const after = pred ? pred.next : head;
    first.prev = pred;
    if (pred) pred.next = first;
    else head = first;
    last.next = after;
    if (after) after.prev = last;
    else tail = last;
  }

  function createBlock(text, origin) {
    const nodes = [];
    for (const ch of Array.from(text)) {
      nodes.push(makeNode(ch, origin));
    }
    return nodes;
  }

  function findRange(view, at, remove) {
    let pos = 0;
    let pred = null;
    const targets = [];
    const limit = at + remove;
    for (let node = head; node; node = node.next) {
      const visible = view === 'draft'
        ? (node.originDraft && node.draftBlockers === 0)
        : (node.originConfirmed && node.confirmedBlockers === 0);
      if (!visible) continue;
      const len = node.ch.length;
      const start = pos;
      const end = pos + len;
      if (end <= at) pred = node;
      if (start >= at && end <= limit) targets.push(node);
      pos = end;
    }
    return { pred, targets };
  }

  function doLocal(event) {
    const { pred, targets } = findRange('draft', event.at, event.remove);
    const edit = {
      id: event.id,
      kind: 'local',
      status: 'pending',
      targets,
      inserted: [],
    };
    const nodes = createBlock(event.text, edit);
    for (const node of nodes) node.originDraft = true;
    edit.inserted = nodes;
    insertAfter(pred, nodes);
    for (const node of targets) {
      node.blockers.push(edit);
      node.draftBlockers++;
    }
    pending.push(edit);
    redo.length = 0;
  }

  function doUndo() {
    if (!pending.length) return;
    const edit = pending.pop();
    edit.status = 'redo';
    for (const node of edit.targets) node.draftBlockers--;
    for (const node of edit.inserted) node.originDraft = false;
    redo.push(edit);
  }

  function doRedo() {
    if (!redo.length) return;
    const edit = redo.pop();
    edit.status = 'pending';
    for (const node of edit.targets) node.draftBlockers++;
    for (const node of edit.inserted) node.originDraft = true;
    pending.push(edit);
  }

  function executeRemote(event) {
    const { pred, targets } = findRange('confirmed', event.at, event.remove);
    const edit = {
      id: null,
      kind: 'remote',
      status: 'remote',
      targets,
      inserted: [],
    };
    const nodes = createBlock(event.text, edit);
    for (const node of nodes) {
      node.originDraft = true;
      node.originConfirmed = true;
    }
    edit.inserted = nodes;
    insertAfter(pred, nodes);
    for (const node of targets) {
      node.blockers.push(edit);
      node.draftBlockers++;
      node.confirmedBlockers++;
    }
  }

  function executeAck(event) {
    const edit = pending.shift();
    edit.status = 'committed';
    for (const node of edit.targets) node.confirmedBlockers++;
    for (const node of edit.inserted) node.originConfirmed = true;
  }

  function acceptServerEvent(event) {
    if (event.rev <= rev) return;
    if (buffer.has(event.rev)) return;
    buffer.set(event.rev, event);
    while (buffer.has(rev + 1)) {
      const next = buffer.get(rev + 1);
      buffer.delete(rev + 1);
      if (next.type === 'remote') executeRemote(next);
      else executeAck(next);
      rev++;
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local':
        doLocal(event);
        break;
      case 'undo':
        doUndo();
        break;
      case 'redo':
        doRedo();
        break;
      case 'remote':
      case 'ack':
        acceptServerEvent(event);
        break;
    }
  }

  let confirmed = '';
  let text = '';
  for (let node = head; node; node = node.next) {
    if (node.originConfirmed && node.confirmedBlockers === 0) confirmed += node.ch;
    if (node.originDraft && node.draftBlockers === 0) text += node.ch;
  }

  const pendingRank = new Map();
  pending.forEach((edit, index) => pendingRank.set(edit, index + 1));

  function rankOf(edit) {
    if (!edit) return 0;
    if (edit.status === 'remote' || edit.status === 'committed') return 0;
    if (edit.status === 'pending') return pendingRank.get(edit);
    return Infinity;
  }

  for (let node = head; node; node = node.next) {
    node._originRank = rankOf(node.origin);
    let blockRank = Infinity;
    for (const edit of node.blockers) {
      const rank = rankOf(edit);
      if (rank < blockRank) blockRank = rank;
    }
    node._blockRank = blockRank;
  }

  const pendingOut = pending.map((edit, index) => {
    const before = index;
    const after = index + 1;
    const splices = [];
    let posBefore = 0;
    let gapStart = 0;
    let oldLen = 0;
    let newText = '';
    for (let node = head; node; node = node.next) {
      const vb = node._originRank <= before && before < node._blockRank;
      const va = node._originRank <= after && after < node._blockRank;
      if (vb && va) {
        if (oldLen !== 0 || newText !== '') splices.push([gapStart, oldLen, newText]);
        posBefore += node.ch.length;
        gapStart = posBefore;
        oldLen = 0;
        newText = '';
      } else {
        if (vb) {
          oldLen += node.ch.length;
          posBefore += node.ch.length;
        }
        if (va) newText += node.ch;
      }
    }
    if (oldLen !== 0 || newText !== '') splices.push([gapStart, oldLen, newText]);
    return { id: edit.id, splices };
  });

  return { rev, confirmed, text, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
