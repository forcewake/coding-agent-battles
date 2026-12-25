import { readFileSync } from 'node:fs';

function characters(text) {
  return Array.from(text, value => ({ value }));
}

function record(order, visible, { id, at, remove, text }) {
  let offset = 0;
  let index = 0;
  const targets = [];
  for (let i = 0; i < order.length && offset < at + remove; i++) {
    const ch = order[i];
    if (!visible.has(ch)) continue;
    if (offset < at) index = i + 1;
    else targets.push(ch);
    offset += ch.value.length;
  }
  const inserted = characters(text);
  order.splice(index, 0, ...inserted);
  return { id, targets, inserted };
}

function enable(visible, edit) {
  for (const ch of edit.targets) visible.delete(ch);
  for (const ch of edit.inserted) visible.add(ch);
  return visible;
}

function splices(order, before, after) {
  const result = [];
  let at = 0;
  let remove = 0;
  let text = '';
  for (const ch of order) {
    const old = before.has(ch);
    const current = after.has(ch);
    if (old && current) {
      if (remove || text) result.push([at, remove, text]);
      at += remove + ch.value.length;
      remove = 0;
      text = '';
    } else if (old) {
      remove += ch.value.length;
    } else if (current) {
      text += ch.value;
    }
  }
  if (remove || text) result.push([at, remove, text]);
  return result;
}

function reconcile({ base, events }) {
  const order = characters(base);
  const confirmed = new Set(order);
  const queue = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const draft = queue.reduce(enable, new Set(confirmed));
        queue.push(record(order, draft, event));
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) redo.push(queue.pop());
        break;
      case 'redo':
        if (redo.length) queue.push(redo.pop());
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffer.has(event.rev)) break;
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          const next = buffer.get(++rev);
          buffer.delete(rev);
          const edit = next.type === 'ack' ? queue.shift() : record(order, confirmed, next);
          enable(confirmed, edit);
        }
        break;
    }
  }

  let draft = confirmed;
  const pending = queue.map(edit => {
    const before = draft;
    draft = enable(new Set(before), edit);
    return { id: edit.id, splices: splices(order, before, draft) };
  });
  const render = view => order.filter(ch => view.has(ch)).map(ch => ch.value).join('');
  return { rev, confirmed: render(confirmed), text: render(draft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
