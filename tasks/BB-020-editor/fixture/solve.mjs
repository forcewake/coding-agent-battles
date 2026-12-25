import { readFileSync } from 'node:fs';

function apply(text, edit) {
  return text.slice(0, edit.at) + edit.text + text.slice(edit.at + edit.remove);
}

function reconcile({ base, events }) {
  let confirmed = base;
  let rev = 0;
  const queue = [];
  const redo = [];

  for (const event of events) {
    switch (event.type) {
      case 'local':
        queue.push(event);
        redo.length = 0;
        break;
      case 'undo':
        if (queue.length) redo.push(queue.pop());
        break;
      case 'redo':
        if (redo.length) queue.push(redo.pop());
        break;
      case 'ack':
        if (event.rev <= rev) break;
        rev = event.rev;
        if (queue[0]?.id === event.id) confirmed = apply(confirmed, queue.shift());
        break;
      case 'remote':
        if (event.rev <= rev) break;
        rev = event.rev;
        confirmed = apply(confirmed, event);
        break;
    }
  }

  const text = queue.reduce(apply, confirmed);
  const pending = queue.map(({ id, at, remove, text }) => ({
    id, splices: [[at, remove, text]],
  }));
  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
