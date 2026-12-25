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
  /** Every anchor emitted on this page, lowercased because case does not distinguish anchors. */
  const used = new Set();
  /** Lowercased slug -> lowest suffix not yet ruled out. Anchors are never freed, so it only grows. */
  const nextSuffix = new Map();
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
    // A numbered anchor can already belong to a heading whose own slug is "<slug>-N".
    let suffix = nextSuffix.get(key) ?? 2;
    while (used.has(`${key}-${suffix}`)) suffix += 1;
    used.add(`${key}-${suffix}`);
    nextSuffix.set(key, suffix + 1);
    result.push(`${base}-${suffix}`);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
