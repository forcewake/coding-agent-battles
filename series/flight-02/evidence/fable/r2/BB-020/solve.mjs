import { readFileSync } from 'node:fs';

// Every code point is one cell with a permanent place in a single sequence.
// A cell remembers the edit that inserted it (null for the base text) and the
// edits that target it; a view is just a rule for which edits count.
const CONFIRMED = 0; // executed by the server
const PENDING = 1;   // in the local queue
const OFF = 2;       // undone, or dropped from the redo stack

const cellsOf = (text, ins) => Array.from(text, ch => ({ ch, ins, dels: [] }));

function reconcile({ base, events }) {
  const cells = cellsOf(base, null);
  const queue = [];
  const redo = [];
  const buffered = new Map();
  let rev = 0;

  const inConfirmed = cell =>
    (cell.ins === null || cell.ins.state === CONFIRMED) &&
    !cell.dels.some(edit => edit.state === CONFIRMED);
  const inDraft = cell =>
    (cell.ins === null || cell.ins.state !== OFF) &&
    !cell.dels.some(edit => edit.state !== OFF);

  // Apply a replacement expressed against one view: target the visible cells
  // in [at, at + remove) and put the new cells right after the visible cell
  // that ends at `at`, ahead of everything else that follows it.
  const replace = (visible, edit, at, remove, text) => {
    const end = at + remove;
    let offset = 0;
    let after = -1;
    for (let i = 0; i < cells.length; i++) {
      const cell = cells[i];
      if (!visible(cell)) continue;
      const next = offset + cell.ch.length;
      if (next <= at) after = i;
      else if (offset < end) cell.dels.push(edit);
      else break;
      offset = next;
    }
    const added = cellsOf(text, edit);
    if (added.length) cells.splice(after + 1, 0, ...added);
  };

  const execute = event => {
    if (event.type === 'remote') {
      replace(inConfirmed, { id: null, state: CONFIRMED }, event.at, event.remove, event.text);
    } else if (queue.length && queue[0].id === event.id) {
      queue.shift().state = CONFIRMED;
    }
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = { id: event.id, state: PENDING };
        replace(inDraft, edit, event.at, event.remove, event.text);
        queue.push(edit);
        for (const dropped of redo) dropped.state = OFF;
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          edit.state = OFF;
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          edit.state = PENDING;
          queue.push(edit);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          rev += 1;
          execute(buffered.get(rev));
          buffered.delete(rev);
        }
        break;
    }
  }

  const render = visible => {
    let out = '';
    for (const cell of cells) if (visible(cell)) out += cell.ch;
    return out;
  };

  // Rebuild each pending edit against the view that holds the confirmed text
  // and the pending edits queued before it.
  queue.forEach((edit, i) => { edit.rank = i; });
  const counts = (edit, upto) =>
    edit.state === CONFIRMED || (edit.state === PENDING && edit.rank < upto);
  const shown = (cell, upto) =>
    (cell.ins === null || counts(cell.ins, upto)) && !cell.dels.some(edit => counts(edit, upto));

  const pending = queue.map((edit, i) => {
    const splices = [];
    let offset = 0;
    let at = 0;
    let remove = 0;
    let text = '';
    const flush = () => {
      if (remove || text) splices.push([at, remove, text]);
      remove = 0;
      text = '';
    };
    for (const cell of cells) {
      const before = shown(cell, i);
      const after = shown(cell, i + 1);
      if (before && after) {
        flush();
        offset += cell.ch.length;
        at = offset;
      } else if (before) {
        remove += cell.ch.length;
        offset += cell.ch.length;
      } else if (after) {
        text += cell.ch;
      }
    }
    flush();
    return { id: edit.id, splices };
  });

  return { rev, confirmed: render(inConfirmed), text: render(inDraft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
