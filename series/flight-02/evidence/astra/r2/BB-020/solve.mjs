import { readFileSync } from 'node:fs';

// Each object is a permanent code-point identity. Server changes are
// irreversible, while pending edits can add and remove their own effects.
function characters(text, committed) {
  return Array.from(text, char => ({
    char, committed, deleted: false, inserted: false, hides: 0,
  }));
}

const onServer = c => c.committed && !c.deleted;
const inDraft = c => (c.committed || c.inserted) && !c.deleted && !c.hides;

function place(order, event, visible) {
  let index = 0;
  let offset = 0;
  const targets = [];
  for (let i = 0; i < order.length && offset < event.at + event.remove; i++) {
    const c = order[i];
    if (!visible(c)) continue;
    if (offset < event.at) index = i + 1;
    else targets.push(c);
    offset += c.char.length;
  }
  const added = characters(event.text, false);
  order.splice(index, 0, ...added);
  return { id: event.id, added, targets };
}

function enable(edit, active) {
  for (const c of edit.added) c.inserted = active;
  for (const c of edit.targets) c.hides += active ? 1 : -1;
}

function commit(edit) {
  for (const c of edit.added) c.committed = true;
  for (const c of edit.targets) c.deleted = true;
}

function upload(order, edit) {
  const before = new Set(order.filter(inDraft));
  enable(edit, true);
  const splices = [];
  let at = 0;
  let remove = 0;
  let text = '';

  function closeGap() {
    if (remove || text) splices.push([at, remove, text]);
    at += remove;
    remove = 0;
    text = '';
  }

  for (const c of order) {
    const old = before.has(c);
    const current = inDraft(c);
    if (old && current) {
      closeGap();
      at += c.char.length;
    } else if (old) {
      remove += c.char.length;
    } else if (current) {
      text += c.char;
    }
  }
  closeGap();
  return { id: edit.id, splices };
}

function reconcile({ base, events }) {
  const order = characters(base, true);
  const queue = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = place(order, event, inDraft);
        enable(edit, true);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          enable(edit, false);
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          enable(edit, true);
          queue.push(edit);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffer.has(event.rev)) break;
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          const next = buffer.get(++rev);
          buffer.delete(rev);
          if (next.type === 'ack') {
            const edit = queue.shift();
            enable(edit, false);
            commit(edit);
          } else {
            commit(place(order, next, onServer));
          }
        }
        break;
    }
  }

  const render = visible => order.filter(visible).map(c => c.char).join('');
  const confirmed = render(onServer);
  for (const edit of queue) enable(edit, false);
  const pending = queue.map(edit => upload(order, edit));
  return { rev, confirmed, text: render(inDraft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
