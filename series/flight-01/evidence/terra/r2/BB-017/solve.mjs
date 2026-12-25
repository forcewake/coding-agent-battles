import { readFileSync } from 'node:fs';

function anchors(events) {
  const used = new Set();
  const next = new Map();
  const result = [];
  for (const event of events) {
    if (event.type === 'reset') {
      used.clear();
      next.clear();
      continue;
    }
    let base = event.text.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');
    if (!event.preserveCase) base = base.toLowerCase();
    if (!base) {
      result.push('');
      continue;
    }
    const key = base.toLowerCase();
    let candidate = base;
    if (used.has(key)) {
      let n = next.get(key) ?? 2;
      while (used.has(`${key}-${n}`)) n++;
      candidate = `${base}-${n}`;
      next.set(key, n + 1);
    }
    used.add(candidate.toLowerCase());
    result.push(candidate);
  }
  return result;
}
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
