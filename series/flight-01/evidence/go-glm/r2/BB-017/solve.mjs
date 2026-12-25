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
  // Lowercased anchors already emitted on this page. Two anchors that
  // differ only in letter case count as the same anchor.
  const used = new Set();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      continue;
    }
    const base = slug(event.text, event.preserveCase);
    if (!base) {
      // An empty slug always emits "" and is never numbered.
      result.push('');
      continue;
    }
    let anchor = base;
    if (used.has(anchor.toLowerCase())) {
      // Lowest integer from 2 upward that yields an unused anchor.
      let n = 2;
      while (used.has(`${base}-${n}`.toLowerCase())) n++;
      anchor = `${base}-${n}`;
    }
    used.add(anchor.toLowerCase());
    // Never change an anchor already emitted: only new headings look here.
    result.push(anchor);
  }
  return result;
}

/** @type {PageEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
