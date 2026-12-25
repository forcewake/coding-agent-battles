import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  const chars = new Map();
  const initial = [];
  let nextChar = 0;
  let order = 0;
  for (const value of base) {
    const id = nextChar++;
    chars.set(id, value);
    initial.push(id);
  }
  const groups = new Map();
  const committed = [];
  let queue = [];
  const redo = [];
  let rev = 0;
  const buffered = new Map();

  function ordered() {
    const out = [];
    function emitChildren(parent) {
      const list = groups.get(parent) || [];
      list.sort((a, b) => b.order - a.order);
      for (const group of list) {
        for (const id of group.ids) {
          out.push(id);
          emitChildren(id);
        }
      }
    }
    emitChildren(null);
    for (const id of initial) {
      out.push(id);
      emitChildren(id);
    }
    return out;
  }

  function visible(active) {
    const hidden = new Set();
    const shown = new Set();
    for (const edit of active) {
      for (const id of edit.targets) hidden.add(id);
      for (const id of edit.inserted) shown.add(id);
    }
    return ordered().filter(id => (initial.includes(id) || shown.has(id)) && !hidden.has(id));
  }

  function utf16Length(ids) {
    let n = 0;
    for (const id of ids) n += chars.get(id).length;
    return n;
  }
  function stringOf(ids) { return ids.map(id => chars.get(id)).join(''); }
  function view(active) { return visible(active); }

  function makeEdit(event, active) {
    const ids = view(active);
    const offsets = [0];
    for (const id of ids) offsets.push(offsets[offsets.length - 1] + chars.get(id).length);
    const begin = offsets.indexOf(event.at);
    const finish = offsets.indexOf(event.at + event.remove);
    const targets = ids.slice(begin, finish);
    const parent = begin === 0 ? null : ids[begin - 1];
    const inserted = [];
    for (const value of event.text) {
      const id = nextChar++;
      chars.set(id, value);
      inserted.push(id);
    }
    if (inserted.length) {
      const key = parent;
      const list = groups.get(key) || [];
      list.push({ order: order++, ids: inserted });
      groups.set(key, list);
    }
    return { id: event.id, targets, inserted };
  }

  function splices(before, edit) {
    const after = visible([...committed, ...queue.slice(0, queue.indexOf(edit)), edit]);
    const afterSet = new Set(after);
    const separators = before.filter(id => afterSet.has(id));
    const result = [];
    let bi = 0, ai = 0, offset = 0;
    for (const separator of [...separators, null]) {
      let bEnd = separator === null ? before.length : before.indexOf(separator, bi);
      let aEnd = separator === null ? after.length : after.indexOf(separator, ai);
      const oldGap = before.slice(bi, bEnd);
      const newGap = after.slice(ai, aEnd);
      const removed = utf16Length(oldGap);
      const inserted = stringOf(newGap);
      if (removed || inserted) result.push([offset, removed, inserted]);
      offset += removed;
      if (separator !== null) {
        const sepLen = chars.get(separator).length;
        offset += sepLen;
        bi = bEnd + 1;
        ai = aEnd + 1;
      }
    }
    return result;
  }

  function execute(event) {
    if (event.type === 'remote') {
      const active = committed;
      committed.push(makeEdit(event, active));
    } else {
      const edit = queue.shift();
      committed.push(edit);
    }
  }

  for (const event of events) {
    if (event.type === 'local') {
      const active = [...committed, ...queue];
      const edit = makeEdit(event, active);
      queue.push(edit);
      redo.length = 0;
    } else if (event.type === 'undo') {
      if (queue.length) redo.push(queue.pop());
    } else if (event.type === 'redo') {
      if (redo.length) queue.push(redo.pop());
    } else if (event.type === 'ack' || event.type === 'remote') {
      if (!buffered.has(event.rev)) buffered.set(event.rev, event);
      while (buffered.has(rev + 1)) {
        const next = buffered.get(rev + 1);
        buffered.delete(rev + 1);
        execute(next);
        rev += 1;
      }
    }
  }

  const confirmedIds = visible(committed);
  const confirmed = stringOf(confirmedIds);
  const textIds = visible([...committed, ...queue]);
  const text = stringOf(textIds);
  const pending = [];
  let active = [...committed];
  for (const edit of queue) {
    const before = visible(active);
    pending.push({ id: edit.id, splices: splices(before, edit) });
    active = [...active, edit];
  }
  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
