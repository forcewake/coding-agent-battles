import { readFileSync } from 'node:fs';

function character(text) {
  // A positive balance means the insertion is active with no active deletion.
  return { text, confirmed: 0, draft: 0 };
}

function toggle(edit, view, change) {
  for (const c of edit.inserted) c[view] += change;
  for (const c of edit.removed) c[view] -= change;
}

function makeEdit(order, event, view) {
  let predecessor = -1;
  let offset = 0;
  const removed = [];
  for (let i = 0; i < order.length; i++) {
    const c = order[i];
    if (c[view] <= 0) continue;
    if (offset < event.at) predecessor = i;
    else if (offset < event.at + event.remove) removed.push(c);
    else break;
    offset += c.text.length;
  }
  const inserted = Array.from(event.text, character);
  order.splice(predecessor + 1, 0, ...inserted);
  return { id: event.id, inserted, removed };
}

function upload(order, edit) {
  const before = order.map(c => c.confirmed > 0);
  toggle(edit, 'confirmed', 1);
  const splices = [];
  let at = 0, remove = 0, text = '';
  function flush() {
    if (remove || text.length) splices.push([at, remove, text]);
    at += remove;
    remove = 0;
    text = '';
  }
  for (let i = 0; i < order.length; i++) {
    const c = order[i];
    const after = c.confirmed > 0;
    if (before[i] && after) {
      flush();
      at += c.text.length;
    } else if (before[i]) remove += c.text.length;
    else if (after) text += c.text;
  }
  flush();
  return { id: edit.id, splices };
}

function reconcile({ base, events }) {
  const order = Array.from(base, text => ({ text, draft: 1, confirmed: 1 }));
  const queue = [], redo = [], buffer = new Map();
  let rev = 0;
  for (const event of events) {
    if (event.type === 'local') {
      const edit = makeEdit(order, event, 'draft');
      toggle(edit, 'draft', 1);
      queue.push(edit);
      redo.length = 0;
    } else if (event.type === 'undo' || event.type === 'redo') {
      const undo = event.type === 'undo';
      const edit = (undo ? queue : redo).pop();
      if (edit) {
        toggle(edit, 'draft', undo ? -1 : 1);
        (undo ? redo : queue).push(edit);
      }
    } else if (event.rev > rev && !buffer.has(event.rev)) {
      buffer.set(event.rev, event);
      while (buffer.has(rev + 1)) {
        const next = buffer.get(++rev);
        buffer.delete(rev);
        if (next.type === 'ack') toggle(queue.shift(), 'confirmed', 1);
        else {
          const edit = makeEdit(order, next, 'confirmed');
          toggle(edit, 'confirmed', 1);
          toggle(edit, 'draft', 1);
        }
      }
    }
  }
  const render = view => order.filter(c => c[view] > 0).map(c => c.text).join('');
  return { rev, confirmed: render('confirmed'), text: render('draft'),
           pending: queue.map(edit => upload(order, edit)) };
}

console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(reconcile)));
