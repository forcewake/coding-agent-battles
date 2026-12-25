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
  // Every emitted nonempty anchor reserves its key and can itself become a base.
  const nextSuffix = new Map();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      nextSuffix.clear();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (!base) {
      result.push('');
      continue;
    }
    const key = base.toLowerCase();
    let anchor = base;
    if (nextSuffix.has(key)) {
      let n = nextSuffix.get(key);
      while (nextSuffix.has(`${key}-${n}`)) n++;
      nextSuffix.set(key, n + 1);
      anchor = `${base}-${n}`;
    }
    nextSuffix.set(anchor.toLowerCase(), 2);
    result.push(anchor);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
