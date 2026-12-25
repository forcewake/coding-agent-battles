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
  const used = new Set(); // lowercased anchors emitted on this page
  const nextSuffix = new Map(); // lowercased slug -> lowest suffix not yet ruled out
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      nextSuffix.clear();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (!base) {
      result.push('');
      continue;
    }
    const key = base.toLowerCase();
    if (!used.has(key)) {
      used.add(key);
      result.push(base);
      continue;
    }
    let n = nextSuffix.get(key) ?? 2;
    while (used.has(`${key}-${n}`)) n += 1;
    nextSuffix.set(key, n + 1);
    used.add(`${key}-${n}`);
    result.push(`${base}-${n}`);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
