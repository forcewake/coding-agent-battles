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
  /** @type {Set<string>} */
  const used = new Set();
  /** @type {Map<string, number>} */
  const nextSuffix = new Map();
  /** @type {string[]} */
  const result = [];

  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      nextSuffix.clear();
      continue;
    }

    const base = slug(event.text, event.preserveCase);
    if (base === '') {
      result.push('');
      continue;
    }

    const baseKey = base.toLowerCase();
    if (!used.has(baseKey)) {
      used.add(baseKey);
      result.push(base);
      continue;
    }

    let n = nextSuffix.get(baseKey) ?? 2;
    while (used.has(`${baseKey}-${n}`)) {
      n += 1;
    }
    nextSuffix.set(baseKey, n + 1);
    used.add(`${baseKey}-${n}`);
    result.push(`${base}-${n}`);
  }

  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
