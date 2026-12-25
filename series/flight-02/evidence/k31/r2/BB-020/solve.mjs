import { readFileSync } from 'node:fs';

const width = char => char.text.codePointAt(0) > 0xffff ? 2 : 1;
const textOf = chars => chars.map(char => char.text).join('');

function reconcile({ base, events }) {
  const chars = Array.from(base, text => ({
    text, confirmed: true, owner: null, executedHidden: false, pendingHidden: 0,
  }));
  let rev = 0;
  const pending = [];
  const redo = [];
  const buffered = new Map();
  const arrivals = new Set();

  function visible(char, view) {
    if (char.executedHidden) return false;
    if (view === 'confirmed') return char.confirmed;
    return (char.confirmed || char.owner?.active) && char.pendingHidden === 0;
  }

  function viewChars(view) {
    return chars.filter(char => visible(char, view));
  }

  function boundaries(view, at, remove) {
    const visibleChars = viewChars(view);
    let units = 0;
    let start = 0;
    while (units < at) {
      units += width(visibleChars[start]);
      start += 1;
    }
    let end = start;
    const finish = at + remove;
    while (units < finish) {
      units += width(visibleChars[end]);
      end += 1;
    }
    return { visibleChars, start, end };
  }

  function makeEdit(event, view, local) {
    const { visibleChars, start, end } = boundaries(view, event.at, event.remove);
    const predecessor = start === 0 ? null : visibleChars[start - 1];
    const position = predecessor === null ? 0 : chars.indexOf(predecessor) + 1;
    const edit = {
      id: event.id,
      active: local,
      targets: visibleChars.slice(start, end),
      inserted: [],
    };
    const inserted = Array.from(event.text, text => ({
      text, confirmed: !local, owner: local ? edit : null,
      executedHidden: false, pendingHidden: 0,
    }));
    edit.inserted = inserted;
    chars.splice(position, 0, ...inserted);
    return edit;
  }

  function disableLocal(edit) {
    edit.active = false;
    for (const char of edit.targets) char.pendingHidden -= 1;
  }

  function enableLocal(edit) {
    edit.active = true;
    for (const char of edit.targets) char.pendingHidden += 1;
  }

  function execute(event) {
    if (event.type === 'remote') {
      const edit = makeEdit(event, 'confirmed', false);
      for (const char of edit.targets) char.executedHidden = true;
      return;
    }
    const edit = pending.shift();
    edit.active = false;
    for (const char of edit.targets) {
      char.pendingHidden -= 1;
      char.executedHidden = true;
    }
    for (const char of edit.inserted) char.confirmed = true;
  }

  function arrive(event) {
    if (arrivals.has(event.rev)) return;
    arrivals.add(event.rev);
    buffered.set(event.rev, event);
    while (buffered.has(rev + 1)) {
      const next = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      rev += 1;
      execute(next);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = makeEdit(event, 'draft', true);
        for (const char of edit.targets) char.pendingHidden += 1;
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length) {
          const edit = pending.pop();
          disableLocal(edit);
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          enableLocal(edit);
          pending.push(edit);
        }
        break;
      case 'remote':
      case 'ack':
        arrive(event);
        break;
    }
  }

  const confirmed = textOf(viewChars('confirmed'));
  const text = textOf(viewChars('draft'));

  // Re-enable the final queue from confirmed solely to describe each edit as
  // identity-delimited replacements. This does not reposition edits.
  const enabled = new Set();
  const temporaryHidden = new Map();
  function temporaryVisible(char) {
    if (char.executedHidden || (temporaryHidden.get(char) ?? 0) > 0) return false;
    return char.confirmed || enabled.has(char.owner);
  }

  function splicesFor(edit) {
    const beforeVisible = new Set(chars.filter(temporaryVisible));
    enabled.add(edit);
    for (const char of edit.targets) {
      temporaryHidden.set(char, (temporaryHidden.get(char) ?? 0) + 1);
    }

    let beforeOffset = 0;
    let gapStart = 0;
    let oldGap = [];
    let newGap = [];
    const splices = [];
    const emit = () => {
      if (oldGap.length || newGap.length) {
        splices.push([
          gapStart,
          oldGap.reduce((sum, char) => sum + width(char), 0),
          textOf(newGap),
        ]);
      }
      oldGap = [];
      newGap = [];
    };

    for (const char of chars) {
      const before = beforeVisible.has(char);
      const after = temporaryVisible(char);
      if (before && after) {
        emit();
        beforeOffset += width(char);
        gapStart = beforeOffset;
      } else if (before) {
        oldGap.push(char);
        beforeOffset += width(char);
      } else if (after) {
        newGap.push(char);
      }
    }
    emit();
    return splices;
  }

  const reportedPending = pending.map(edit => ({ id: edit.id, splices: splicesFor(edit) }));
  return { rev, confirmed, text, pending: reportedPending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
