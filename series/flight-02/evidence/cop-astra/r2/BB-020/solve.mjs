import { readFileSync } from 'node:fs';

// Object identity distinguishes equal code points, even across undo and redo.
const characters = text => Array.from(text, char => ({ char }));

function capture(order, visible, event) {
  let offset = 0;
  let position = 0;
  const removed = [];
  const end = event.at + event.remove;
  for (let i = 0; i < order.length && offset < end; i++) {
    const node = order[i];
    if (!visible.has(node)) continue;
    if (offset < event.at) position = i + 1;
    else removed.push(node);
    offset += node.char.length;
  }
  const inserted = characters(event.text);
  order.splice(position, 0, ...inserted);
  return { id: event.id, removed, inserted };
}

function enable(visible, edit) {
  for (const node of edit.removed) visible.delete(node);
  for (const node of edit.inserted) visible.add(node);
}

function splices(order, before, after) {
  const changes = [];
  let at = 0;
  let remove = 0;
  let text = '';
  function flush() {
    if (remove || text) changes.push([at, remove, text]);
    at += remove;
    remove = 0;
    text = '';
  }
  for (const node of order) {
    const old = before.has(node);
    const current = after.has(node);
    if (old && current) {
      flush();
      at += node.char.length;
    } else if (old) {
      remove += node.char.length;
    } else if (current) {
      text += node.char;
    }
  }
  flush();
  return changes;
}

function reconcile({ base, events }) {
  const order = characters(base);
  const server = new Set(order);
  const queue = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const draft = new Set(server);
        for (const edit of queue) enable(draft, edit);
        queue.push(capture(order, draft, event));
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
          const edit = next.type === 'ack' ? queue.shift() : capture(order, server, next);
          enable(server, edit);
        }
        break;
    }
  }

  const render = visible => order.filter(node => visible.has(node)).map(node => node.char).join('');
  const confirmed = render(server);
  const draft = new Set(server);
  const pending = queue.map(edit => {
    const before = new Set(draft);
    enable(draft, edit);
    return { id: edit.id, splices: splices(order, before, draft) };
  });
  return { rev, confirmed, text: render(draft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
