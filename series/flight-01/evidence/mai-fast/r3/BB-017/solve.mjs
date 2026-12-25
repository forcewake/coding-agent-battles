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
  const seen = new Set();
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

    let anchor = base;
    let key = anchor.toLowerCase();
    let suffix = 2;
    while (seen.has(key)) {
      anchor = `${base}-${suffix}`;
      key = anchor.toLowerCase();
      suffix += 1;
    }
    seen.add(key);
    result.push(anchor);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
