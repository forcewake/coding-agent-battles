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
  // Anchors already emitted on this page, lowercased because case does not distinguish them.
  let used = new Set();
  // Per slug, the lowest suffix that may still be free. Anchors are never released
  // within a page, so every smaller suffix stays taken.
  let nextSuffix = new Map();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used = new Set();
      nextSuffix = new Map();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (!base) {
      result.push('');
      continue;
    }
    const key = base.toLowerCase();
    let anchor = base;
    if (used.has(key)) {
      let n = nextSuffix.get(key) ?? 2;
      while (used.has(`${key}-${n}`)) n += 1;
      nextSuffix.set(key, n + 1);
      anchor = `${base}-${n}`;
    }
    used.add(anchor.toLowerCase());
    result.push(anchor);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
