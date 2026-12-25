import { readFileSync } from 'node:fs';

/**
 * Every code point ever inserted stays in one list, in its permanent place.
 * For both views a character records whether its insertion is included and
 * how many included edits target it.
 *
 * @typedef {{text: string, confirmed: boolean, draft: boolean,
 *     confirmedHits: number, draftHits: number}} Char
 * @typedef {{id?: string, inserted: Char[], targets: Char[]}} Edit
 */

const inConfirmed = char => char.confirmed && char.confirmedHits === 0;
const inDraft = char => char.draft && char.draftHits === 0;

const makeChars = text => Array.from(text, point => ({
  text: point, confirmed: false, draft: false, confirmedHits: 0, draftHits: 0,
}));

function includeInConfirmed(edit) {
  for (const char of edit.inserted) char.confirmed = true;
  for (const char of edit.targets) char.confirmedHits += 1;
}

function includeInDraft(edit) {
  for (const char of edit.inserted) char.draft = true;
  for (const char of edit.targets) char.draftHits += 1;
}

function excludeFromDraft(edit) {
  for (const char of edit.inserted) char.draft = false;
  for (const char of edit.targets) char.draftHits -= 1;
}

const read = (chars, visible) => chars.filter(visible).map(char => char.text).join('');

/** Resolve a range of a view to identities and place the new characters. */
function resolve(chars, visible, { id, at, remove, text }) {
  const targets = [];
  let place = 0;
  let offset = 0;
  for (let i = 0; i < chars.length && offset < at + remove; i += 1) {
    if (!visible(chars[i])) continue;
    if (offset < at) place = i + 1;
    else targets.push(chars[i]);
    offset += chars[i].text.length;
  }
  const inserted = makeChars(text);
  chars.splice(place, 0, ...inserted);
  return { id, inserted, targets };
}

/** Include an edit in confirmed and describe the change as splices. */
function upload(chars, edit) {
  const before = new Set(chars.filter(inConfirmed));
  includeInConfirmed(edit);
  const splices = [];
  let at = 0;
  let removed = 0;
  let added = '';
  const closeGap = () => {
    if (removed || added) splices.push([at, removed, added]);
    at += removed;
    removed = 0;
    added = '';
  };
  for (const char of chars) {
    const was = before.has(char);
    const is = inConfirmed(char);
    if (was && is) {
      closeGap();
      at += char.text.length;
    } else if (was) {
      removed += char.text.length;
    } else if (is) {
      added += char.text;
    }
  }
  closeGap();
  return { id: edit.id, splices };
}

function reconcile({ base, events }) {
  const chars = makeChars(base);
  for (const char of chars) char.confirmed = char.draft = true;
  let rev = 0;
  /** @type {Edit[]} */
  const queue = [];
  /** @type {Edit[]} */
  const redo = [];
  const waiting = new Map();

  const execute = event => {
    if (event.type === 'ack') {
      includeInConfirmed(queue.shift());
      return;
    }
    const edit = resolve(chars, inConfirmed, event);
    includeInConfirmed(edit);
    includeInDraft(edit);
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = resolve(chars, inDraft, event);
        includeInDraft(edit);
        queue.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          excludeFromDraft(edit);
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          includeInDraft(edit);
          queue.push(edit);
        }
        break;
      case 'ack':
      case 'remote':
        if (event.rev <= rev || waiting.has(event.rev)) break;
        waiting.set(event.rev, event);
        while (waiting.has(rev + 1)) {
          rev += 1;
          const next = waiting.get(rev);
          waiting.delete(rev);
          execute(next);
        }
        break;
    }
  }

  const confirmed = read(chars, inConfirmed);
  const text = read(chars, inDraft);
  return { rev, confirmed, text, pending: queue.map(edit => upload(chars, edit)) };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
