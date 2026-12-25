import { readFileSync } from 'node:fs';
function reconcile({base, events}) {
  const chars = [...base].map(ch => ({ch, creator: null}));
  const committed = [], pending = [], redo = [], buffer = new Map();
  let rev = 0;
  function visible(edits) {
    const active = new Set(edits), hidden = new Set();
    for (const edit of edits) for (const c of edit.targets) hidden.add(c);
    return chars.filter(c => (!c.creator || active.has(c.creator)) && !hidden.has(c));
  }
  function make(event, current) {
    let offset = 0, start = 0;
    while (offset < event.at) offset += current[start++].ch.length;
    let end = start, length = 0;
    while (length < event.remove) length += current[end++].ch.length;
    const edit = {id:event.id, targets:current.slice(start,end)};
    const added = [...event.text].map(ch => ({ch, creator:edit}));
    const index = start === 0 ? 0 : chars.indexOf(current[start-1])+1;
    chars.splice(index, 0, ...added);
    return edit;
  }
  for (const event of events) {
    if (event.type === 'local') {
      pending.push(make(event, visible([...committed,...pending]))); redo.length = 0;
    } else if (event.type === 'undo') {
      if (pending.length) redo.push(pending.pop());
    } else if (event.type === 'redo') {
      if (redo.length) pending.push(redo.pop());
    } else {
      if (event.rev <= rev || buffer.has(event.rev)) continue;
      buffer.set(event.rev, event);
      while (buffer.has(rev+1)) {
        const next = buffer.get(++rev); buffer.delete(rev);
        if (next.type === 'remote') committed.push(make(next, visible(committed)));
        else committed.push(pending.shift());
      }
    }
  }
  const confirmedChars = visible(committed);
  let before = confirmedChars;
  const result = [];
  const enabled = [...committed];
  for (const edit of pending) {
    enabled.push(edit);
    const after = visible(enabled), afterSet = new Set(after), beforeSet = new Set(before);
    const separators = before.filter(c => afterSet.has(c));
    const splices = []; let i = 0, j = 0, at = 0;
    for (const sep of [...separators, null]) {
      let remove = 0, text = '';
      while (i < before.length && before[i] !== sep) { remove += before[i].ch.length; i++; }
      while (j < after.length && after[j] !== sep) { text += after[j].ch; j++; }
      if (remove || text) splices.push([at, remove, text]);
      at += remove;
      if (sep) { at += sep.ch.length; i++; j++; }
    }
    result.push({id: edit.id, splices}); before = after;
  }
  return {rev, confirmed: confirmedChars.map(c=>c.ch).join(''), text: before.map(c=>c.ch).join(''), pending: result};
}
console.log(JSON.stringify(JSON.parse(readFileSync(0,'utf8')).map(reconcile)));
