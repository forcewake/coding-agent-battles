import { readFileSync } from 'node:fs';

// Each object is a distinct identity. The array retains even hidden characters.
const characters = text => Array.from(text, value => ({ value }));

function enable(view, edit) {
  for (const ch of edit.removed) view.delete(ch);
  for (const ch of edit.inserted) view.add(ch);
}

function splicesFor(order, before, after) {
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

  for (const ch of order) {
    const old = before.has(ch);
    const current = after.has(ch);
    if (old && current) {
      flush();
      at += ch.value.length;
    } else if (old) {
      remove += ch.value.length;
    } else if (current) {
      text += ch.value;
    }
  }
  flush();
  return splices;
}

function reconcile({ base, events }) {
  const order = characters(base);
  const server = new Set(order);
  const queue = [];
  const redo = [];
  const buffer = new Map();
  let rev = 0;

  function prepare(event, view) {
    const removed = [];
    let position = 0;
    let offset = 0;
    for (let i = 0; i < order.length && offset < event.at + event.remove; i++) {
      const ch = order[i];
      if (!view.has(ch)) continue;
      if (offset < event.at) position = i + 1;
      else removed.push(ch);
      offset += ch.value.length;
    }
    const inserted = characters(event.text);
    order.splice(position, 0, ...inserted);
    return { id: event.id, removed, inserted };
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const draft = new Set(server);
        for (const edit of queue) enable(draft, edit);
        queue.push(prepare(event, draft));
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
          const edit = next.type === 'ack' ? queue.shift() : prepare(next, server);
          enable(server, edit);
        }
        break;
    }
  }

  const render = view => order.filter(ch => view.has(ch)).map(ch => ch.value).join('');
  let view = server;
  const pending = queue.map(edit => {
    const before = view;
    view = new Set(before);
    enable(view, edit);
    return { id: edit.id, splices: splicesFor(order, before, view) };
  });
  return { rev, confirmed: render(server), text: render(view), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
