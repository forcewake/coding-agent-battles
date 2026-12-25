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
  // Lowercased anchors already emitted on this page.
  const used = new Set();
  // Lowest suffix still worth trying per slug. Anchors are never freed within
  // a page, so suffixes below it stay taken.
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
