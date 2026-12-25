import { readFileSync } from 'node:fs';

/*
 * Every UTF-16 unit ever inserted keeps a permanent slot in `chars`. Ranges
 * never split a surrogate pair, so the two halves of a pair always share
 * their visibility and stay adjacent.
 *
 * Views: 0 = confirmed, 1 = draft, 2 = scratch view used for the report.
 */
const CONFIRMED = 0;
const DRAFT = 1;
const SCRATCH = 2;

const makeChar = unit => ({ unit, shown: [false, false, false], hides: [0, 0, 0] });
const visible = (char, view) => char.shown[view] && char.hides[view] === 0;

function enable(edit, view) {
  for (const char of edit.inserted) char.shown[view] = true;
  for (const char of edit.targets) char.hides[view]++;
}

function disable(edit, view) {
  for (const char of edit.inserted) char.shown[view] = false;
  for (const char of edit.targets) char.hides[view]--;
}

function reconcile({ base, events }) {
  const chars = base.split('').map(makeChar);
  for (const char of chars) char.shown[CONFIRMED] = char.shown[DRAFT] = true;

  let rev = 0;
  const queue = [];
  const redo = [];
  const buffered = new Map();

  // Resolve an edit against a view and give its new characters their place.
  function create({ id, at, remove, text }, view) {
    const targets = [];
    let slot = 0;
    let offset = 0;
    for (let i = 0; i < chars.length && offset < at + remove; i++) {
      if (!visible(chars[i], view)) continue;
      offset++;
      if (offset === at) slot = i + 1;
      if (offset > at) targets.push(chars[i]);
    }
    const inserted = text.split('').map(makeChar);
    chars.splice(slot, 0, ...inserted);
    return { id, targets, inserted };
  }

  function execute(event) {
    if (event.type === 'ack') {
      enable(queue.shift(), CONFIRMED);
    } else {
      const edit = create(event, CONFIRMED);
      enable(edit, CONFIRMED);
      enable(edit, DRAFT);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = create(event, DRAFT);
        enable(edit, DRAFT);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          disable(edit, DRAFT);
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          enable(edit, DRAFT);
          queue.push(edit);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          const next = buffered.get(++rev);
          buffered.delete(rev);
          execute(next);
        }
        break;
    }
  }

  const render = view => chars.filter(c => visible(c, view)).map(c => c.unit).join('');

  for (const char of chars) {
    char.shown[SCRATCH] = char.shown[CONFIRMED];
    char.hides[SCRATCH] = char.hides[CONFIRMED];
  }
  const pending = queue.map(edit => {
    const before = chars.map(char => visible(char, SCRATCH));
    enable(edit, SCRATCH);
    const splices = [];
    let offset = 0;
    let start = 0;
    let text = '';
    const close = () => {
      if (offset > start || text) splices.push([start, offset - start, text]);
    };
    chars.forEach((char, i) => {
      const after = visible(char, SCRATCH);
      if (before[i] && after) {
        close();
        start = ++offset;
        text = '';
      } else if (before[i]) {
        offset++;
      } else if (after) {
        text += char.unit;
      }
    });
    close();
    return { id: edit.id, splices };
  });

  return { rev, confirmed: render(CONFIRMED), text: render(DRAFT), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
