import { readFileSync } from 'node:fs';

const characters = text => Array.from(text, char => ({ char }));

function place(order, view, { id, at, remove, text }) {
  let offset = 0;
  let position = 0;
  const targets = [];
  for (let i = 0; i < order.length && offset < at + remove; ++i) {
    const item = order[i];
    if (!view.has(item)) continue;
    if (offset < at) position = i + 1;
    else targets.push(item);
    offset += item.char.length;
  }
  const inserted = characters(text);
  order.splice(position, 0, ...inserted);
  return { id, targets, inserted };
}

function enable(view, edit) {
  for (const item of edit.targets) view.delete(item);
  for (const item of edit.inserted) view.add(item);
}

function splices(order, before, after) {
  const result = [];
  let at = 0;
  let remove = 0;
  let text = '';
  function finishGap() {
    if (remove || text) result.push([at, remove, text]);
    at += remove;
    remove = 0;
    text = '';
  }
  for (const item of order) {
    const old = before.has(item);
    const current = after.has(item);
    if (old && current) {
      finishGap();
      at += item.char.length;
    } else if (old) remove += item.char.length;
    else if (current) text += item.char;
  }
  finishGap();
  return result;
}

function reconcile({ base, events }) {
  const order = characters(base);
  const server = new Set(order);
  let draft = new Set(server);
  const queue = [];
  const redo = [];
  const buffered = new Map();
  let rev = 0;

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = place(order, draft, event);
        enable(draft, edit);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (!queue.length) break;
        redo.push(queue.pop());
        // A remote may also have deleted some of the undone edit's targets.
        draft = new Set(server);
        for (const edit of queue) enable(draft, edit);
        break;
      case 'redo': {
        if (!redo.length) break;
        const edit = redo.pop();
        queue.push(edit);
        enable(draft, edit);
        break;
      }
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          const next = buffered.get(++rev);
          buffered.delete(rev);
          if (next.type === 'ack') {
            enable(server, queue.shift());
          } else {
            const edit = place(order, server, next);
            enable(server, edit);
            enable(draft, edit);
          }
        }
        break;
    }
  }

  const render = view => order.filter(item => view.has(item)).map(item => item.char).join('');
  let before = server;
  const pending = queue.map(edit => {
    const after = new Set(before);
    enable(after, edit);
    const changes = splices(order, before, after);
    before = after;
    return { id: edit.id, splices: changes };
  });
  return { rev, confirmed: render(server), text: render(draft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
