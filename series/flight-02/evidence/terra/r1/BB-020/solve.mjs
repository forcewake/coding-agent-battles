import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  let next = 0, rev = 0;
  const sequence = Array.from(base, ch => ({ id: next++, ch, owner: null }));
  const committed = [], queue = [], redo = [], buffer = new Map(), seen = new Set();
  function view(edits) {
    const enabled = new Set(edits);
    const hidden = new Set();
    for (const edit of edits) for (const id of edit.targets) hidden.add(id);
    return sequence.filter(c => (c.owner === null || enabled.has(c.owner)) && !hidden.has(c.id));
  }
  function create(event, edits) {
    const visible = view(edits);
    let offset = 0, start = 0, end = 0;
    while (start < visible.length && offset < event.at) offset += visible[start++].ch.length;
    end = start;
    while (end < visible.length && offset < event.at + event.remove) offset += visible[end++].ch.length;
    const edit = { id: event.id, targets: visible.slice(start, end).map(c => c.id) };
    const index = start === 0 ? 0 : sequence.indexOf(visible[start - 1]) + 1;
    const chars = Array.from(event.text, ch => ({ id: next++, ch, owner: edit }));
    sequence.splice(index, 0, ...chars);
    return edit;
  }
  function text(chars) { return chars.map(c => c.ch).join(''); }
  function splices(before, after) {
    const afterIds = new Set(after.map(c => c.id));
    const common = before.filter(c => afterIds.has(c.id));
    const result = [];
    let i = 0, j = 0, offset = 0;
    for (const separator of [...common, null]) {
      let old = '', replacement = '';
      while (i < before.length && before[i] !== separator) old += before[i++].ch;
      while (j < after.length && after[j] !== separator) replacement += after[j++].ch;
      if (old || replacement) result.push([offset, old.length, replacement]);
      offset += old.length;
      if (separator) { offset += separator.ch.length; i++; j++; }
    }
    return result;
  }
  for (const event of events) {
    if (event.type === 'local') {
      queue.push(create(event, [...committed, ...queue]));
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (queue.length) redo.push(queue.pop());
    } else if (event.type === 'redo') {
      if (redo.length) queue.push(redo.pop());
    } else {
      if (!seen.has(event.rev)) { seen.add(event.rev); buffer.set(event.rev, event); }
      while (buffer.has(rev + 1)) {
        const server = buffer.get(++rev);
        buffer.delete(rev);
        if (server.type === 'remote') committed.push(create(server, committed));
        else committed.push(queue.shift());
      }
    }
  }
  const confirmedView = view(committed);
  let before = confirmedView;
  const active = [...committed], pending = [];
  for (const edit of queue) {
    active.push(edit);
    const after = view(active);
    pending.push({ id: edit.id, splices: splices(before, after) });
    before = after;
  }
  return { rev, confirmed: text(confirmedView), text: text(before), pending };
}

console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(reconcile)));
