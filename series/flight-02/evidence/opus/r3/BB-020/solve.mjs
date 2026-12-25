import { readFileSync } from 'node:fs';

/**
 * A code point with a permanent place in the session's character sequence.
 * For each view it records whether its insertion is included and how many
 * included edits target it.
 * @typedef {{text: string, inConfirmed: boolean, inDraft: boolean,
 *   confirmedHides: number, draftHides: number}} Char
 * @typedef {{id?: string, chars: Char[], targets: Char[]}} Edit
 */

const inConfirmed = char => char.inConfirmed && char.confirmedHides === 0;
const inDraft = char => char.inDraft && char.draftHides === 0;

const makeChars = text => Array.from(text, unit => ({
  text: unit, inConfirmed: false, inDraft: false, confirmedHides: 0, draftHides: 0,
}));

function setDraft(edit, on) {
  for (const char of edit.chars) char.inDraft = on;
  for (const char of edit.targets) char.draftHides += on ? 1 : -1;
}

function confirm(edit) {
  for (const char of edit.chars) char.inConfirmed = true;
  for (const char of edit.targets) char.confirmedHides++;
}

function render(chars, visible) {
  let text = '';
  for (const char of chars) if (visible(char)) text += char.text;
  return text;
}

/** Resolve a range against one view and place its text in the sequence. */
function place(chars, visible, { id, at, remove, text }) {
  const targets = [];
  let offset = 0;
  let index = 0;
  for (let i = 0; i < chars.length && offset < at + remove; i++) {
    const char = chars[i];
    if (!visible(char)) continue;
    if (offset >= at) targets.push(char);
    offset += char.text.length;
    if (offset <= at) index = i + 1;
  }
  const added = makeChars(text);
  chars.splice(index, 0, ...added);
  return { id, chars: added, targets };
}

/** Enable a pending edit on top of the confirmed view and describe the change. */
function upload(chars, edit) {
  const before = chars.map(inConfirmed);
  confirm(edit);
  const splices = [];
  let offset = 0;
  let removed = 0;
  let text = '';
  const flush = () => {
    if (removed || text) splices.push([offset, removed, text]);
    offset += removed;
    removed = 0;
    text = '';
  };
  chars.forEach((char, i) => {
    const after = inConfirmed(char);
    if (before[i] && after) {
      flush();
      offset += char.text.length;
    } else if (before[i]) {
      removed += char.text.length;
    } else if (after) {
      text += char.text;
    }
  });
  flush();
  return { id: edit.id, splices };
}

function reconcile({ base, events }) {
  const chars = makeChars(base);
  const original = { chars: [...chars], targets: [] };
  confirm(original);
  setDraft(original, true);

  let rev = 0;
  /** @type {Edit[]} */
  const queue = [];
  /** @type {Edit[]} */
  const redo = [];
  const buffered = new Map();

  const execute = event => {
    if (event.type === 'ack') {
      confirm(queue.shift());
      return;
    }
    const edit = place(chars, inConfirmed, event);
    confirm(edit);
    setDraft(edit, true);
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = place(chars, inDraft, event);
        setDraft(edit, true);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (!queue.length) break;
        redo.push(queue.pop());
        setDraft(redo.at(-1), false);
        break;
      case 'redo':
        if (!redo.length) break;
        queue.push(redo.pop());
        setDraft(queue.at(-1), true);
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          rev++;
          const next = buffered.get(rev);
          buffered.delete(rev);
          execute(next);
        }
        break;
    }
  }

  const confirmed = render(chars, inConfirmed);
  const text = render(chars, inDraft);
  // Uploading mutates the confirmed view, so it comes last.
  const pending = queue.map(edit => upload(chars, edit));
  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
