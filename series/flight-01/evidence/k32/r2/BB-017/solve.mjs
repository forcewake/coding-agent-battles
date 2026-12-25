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
  const used = new Set();
  const nextN = new Map();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      nextN.clear();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (base === '') {
      result.push('');
      continue;
    }
    const lowerBase = base.toLowerCase();
    if (!used.has(lowerBase)) {
      used.add(lowerBase);
      result.push(base);
      continue;
    }
    let n = nextN.get(lowerBase) ?? 2;
    while (used.has(`${lowerBase}-${n}`)) {
      n += 1;
    }
    nextN.set(lowerBase, n + 1);
    used.add(`${lowerBase}-${n}`);
    result.push(`${base}-${n}`);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
