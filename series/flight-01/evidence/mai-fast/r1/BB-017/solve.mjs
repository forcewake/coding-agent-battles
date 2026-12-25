import { readFileSync } from 'node:fs';

/**
 * @typedef {{type: 'heading', text: string, preserveCase: boolean} | {type: 'reset'}} PageEvent
 */

/** @param {string} text @param {boolean} preserveCase */
function slug(text, preserveCase) {
  const joined = text.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  return preserveCase ? joined : joined.toLowerCase();
}

/** @param {PageEvent[]} events @returns {string[]} */
function anchors(events) {
  const used = new Set();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      continue;
    }

    const base = slug(event.text, event.preserveCase);
    if (!base) {
      result.push('');
      continue;
    }

    let candidate = base;
    if (used.has(candidate.toLowerCase())) {
      let number = 2;
      candidate = `${base}-${number}`;
      while (used.has(candidate.toLowerCase())) {
        number += 1;
        candidate = `${base}-${number}`;
      }
    }

    used.add(candidate.toLowerCase());
    result.push(candidate);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
