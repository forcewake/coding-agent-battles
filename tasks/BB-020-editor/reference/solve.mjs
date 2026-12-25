import { readFileSync } from 'node:fs';

function letters(text, creator) {
  return Array.from(text, char => ({ char, creator, erasers: [] }));
}

function view(order, included) {
  return order.filter(c => included.has(c.creator) && !c.erasers.some(e => included.has(e)));
}

function string(chars) {
  return chars.map(c => c.char).join('');
}

function boundary(chars, units) {
  let i = 0;
  while (units > 0) units -= chars[i++].char.length;
  return i;
}

function record(order, visible, edit) {
  const start = boundary(visible, edit.at);
  const end = boundary(visible, edit.at + edit.remove);
  for (const c of visible.slice(start, end)) c.erasers.push(edit);
  const position = start ? order.indexOf(visible[start - 1]) + 1 : 0;
  order.splice(position, 0, ...letters(edit.text, edit));
}

function patch(order, before, after) {
  const old = new Set(before);
  const next = new Set(after);
  const splices = [];
  let at = 0;
  let gap = null;
  for (const c of order) {
    const left = old.has(c);
    const right = next.has(c);
    if (left && right) {
      gap = null;
    } else if (left || right) {
      if (!gap) {
        gap = [at, 0, ''];
        splices.push(gap);
      }
      if (left) gap[1] += c.char.length;
      else gap[2] += c.char;
    }
    if (left) at += c.char.length;
  }
  return splices;
}

function reconcile({ base, events }) {
  // null owns the base text. Committing a local edit simply changes its membership.
  const order = letters(base, null);
  const committed = new Set([null]);
  const queue = [];
  const redo = [];
  const inbox = new Map();
  let rev = 0;
  for (const event of events) {
    switch (event.type) {
      case 'local':
        record(order, view(order, new Set([...committed, ...queue])), event);
        queue.push(event);
        redo.length = 0;
        break;
      case 'undo':
        if (queue.length) redo.push(queue.pop());
        break;
      case 'redo':
        if (redo.length) queue.push(redo.pop());
        break;
      default:
        if (!inbox.has(event.rev)) inbox.set(event.rev, event);
        while (inbox.has(rev + 1)) {
          const change = inbox.get(++rev);
          if (change.type === 'ack') {
            committed.add(queue.shift());
          } else {
            record(order, view(order, committed), change);
            committed.add(change);
          }
        }
    }
  }

  const enabled = new Set(committed);
  let current = view(order, enabled);
  const confirmed = string(current);
  const pending = queue.map(edit => {
    const before = current;
    enabled.add(edit);
    current = view(order, enabled);
    return { id: edit.id, splices: patch(order, before, current) };
  });
  return { rev, confirmed, text: string(current), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
