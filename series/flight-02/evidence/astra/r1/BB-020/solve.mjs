import { readFileSync } from 'node:fs';

function characters(text, initial) {
  return Array.from(text, value => ({ value, server: initial, draft: initial }));
}

// Each enabled insertion contributes one, each deletion subtracts one.
// A positive balance means the character is visible in that view.
function toggle(edit, view, delta) {
  for (const ch of edit.inserted) ch[view] += delta;
  for (const ch of edit.removed) ch[view] -= delta;
}

function createEdit(order, event, view) {
  const { id, at, remove, text } = event;
  const inserted = characters(text, 0);
  const removed = [];
  let index = 0;
  let offset = 0;
  let position = 0;
  while (index < order.length && offset < at + remove) {
    const ch = order[index++];
    if (ch[view] <= 0) continue;
    if (offset < at) position = index;
    else removed.push(ch);
    offset += ch.value.length;
  }
  order.splice(position, 0, ...inserted);
  return { id, inserted, removed };
}

function enableAndDiff(order, edit) {
  const splices = [];
  let at = 0;
  let remove = 0;
  let text = '';
  function flush() {
    if (remove || text) splices.push([at, remove, text]);
    at += remove;
    remove = 0;
    text = '';
  }
  // Start with identical views. Advance draft, compare by identity,
  // then bring the working server view forward for the next edit.
  toggle(edit, 'draft', 1);
  for (const ch of order) {
    if (ch.server > 0 && ch.draft > 0) {
      flush();
      at += ch.value.length;
    } else if (ch.server > 0) {
      remove += ch.value.length;
    } else if (ch.draft > 0) {
      text += ch.value;
    }
  }
  flush();
  toggle(edit, 'server', 1);
  return { id: edit.id, splices };
}

function reconcile({ base, events }) {
  const order = characters(base, 1);
  const queue = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  for (const event of events) {
    if (event.type === 'local') {
      const edit = createEdit(order, event, 'draft');
      toggle(edit, 'draft', 1);
      queue.push(edit);
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (!queue.length) continue;
      const edit = queue.pop();
      toggle(edit, 'draft', -1);
      redo.push(edit);
    } else if (event.type === 'redo') {
      if (!redo.length) continue;
      const edit = redo.pop();
      toggle(edit, 'draft', 1);
      queue.push(edit);
    } else {
      if (event.rev <= rev || buffer.has(event.rev)) continue;
      buffer.set(event.rev, event);
      while (buffer.has(rev + 1)) {
        const next = buffer.get(++rev);
        buffer.delete(rev);
        if (next.type === 'ack') {
          toggle(queue.shift(), 'server', 1);
        } else {
          const edit = createEdit(order, next, 'server');
          toggle(edit, 'server', 1);
          toggle(edit, 'draft', 1);
        }
      }
    }
  }

  const read = view => order.filter(ch => ch[view] > 0).map(ch => ch.value).join('');
  const confirmed = read('server');
  for (const ch of order) ch.draft = ch.server;
  const pending = queue.map(edit => enableAndDiff(order, edit));
  return { rev, confirmed, text: read('draft'), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
