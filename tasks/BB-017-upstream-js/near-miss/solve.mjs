import { readFileSync } from 'node:fs';

/**
 * @typedef {{type: 'heading', text: string, preserveCase: boolean} | {type: 'reset'}} PageEvent
 */

/** @param {string} text @param {boolean} preserveCase */
function slug(text, preserveCase) {
  const joined = text.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return preserveCase ? joined : joined.toLowerCase();
}

/** @param {PageEvent[]} events @returns {string[]} */
function anchors(events) {
  const seen = new Map();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      seen.clear();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (!base) {
      result.push('');
      continue;
    }
    const key = base.toLowerCase();
    const count = (seen.get(key) ?? 0) + 1;
    seen.set(key, count);
    const anchor = count === 1 ? base : `${base}-${count}`;
    // A generated anchor is taken too, so count it as a use of that slug.
    if (count > 1) seen.set(anchor.toLowerCase(), 1);
    result.push(anchor);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
