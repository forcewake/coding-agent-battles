import { readFileSync } from 'node:fs';

function slug(text, preserveCase) {
  const joined = text.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return preserveCase ? joined : joined.toLowerCase();
}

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
    let anchor = base;
    if (used.has(anchor.toLowerCase())) {
      let suffix = 2;
      do {
        anchor = `${base}-${suffix++}`;
      } while (used.has(anchor.toLowerCase()));
    }
    used.add(anchor.toLowerCase());
    result.push(anchor);
  }
  return result;
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(anchors)));
