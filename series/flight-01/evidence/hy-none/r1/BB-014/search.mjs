import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 * @typedef {{scope: Scope, query: string, status: 'idle'|'loading'|'ready'|'error',
 *   items: Item[], selected: string|null, more: boolean, requests: Request[]}} State
 * @typedef {{type: 'search', scope: Scope, query: string}
 *   | {type: 'next'|'retry'|'cancel'}
 *   | {type: 'move', by: -1|1}
 *   | {type: 'success', request: number, items: Item[], more: boolean}
 *   | {type: 'failure', request: number}} PickerEvent
 */

/** @returns {State} */
function initial() {
  return { scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests: [] };
}

/** @typedef {{s: State, active: number|null, failedPage: number|null, page: number|null}} Box */

/** @param {Box} box @param {number} page @returns {Box} */
function start(box, page) {
  const s = box.s;
  const request = { scope: s.scope, query: s.query, page };
  return {
    s: { ...s, status: 'loading', requests: [...s.requests, request] },
    active: s.requests.length + 1,
    failedPage: null,
    page,
  };
}

/** @param {Box} box @param {PickerEvent} event @returns {Box} */
function reduce(box, event) {
  const { s, active, failedPage, page } = box;
  const { requests, items, selected, status } = s;
  switch (event.type) {
    case 'cancel':
      return { s: { ...initial(), requests }, active: null, failedPage: null, page: null };
    case 'search': {
      const query = event.query.trim();
      if (event.scope === s.scope && query === s.query) return box;
      const fresh = { ...initial(), requests, scope: event.scope, query };
      const next = { s: fresh, active: null, failedPage: null, page: null };
      return query ? start(next, 1) : next;
    }
    case 'next':
      return status === 'ready' && s.more && page !== null ? start(box, page + 1) : box;
    case 'retry':
      return status === 'error' && failedPage !== null ? start(box, failedPage) : box;
    case 'move': {
      if (!items.length) return box;
      const index = items.findIndex(item => item.id === selected);
      const next = index < 0
        ? (event.by === 1 ? 0 : items.length - 1)
        : (index + event.by + items.length) % items.length;
      return { ...box, s: { ...s, selected: items[next].id } };
    }
    case 'failure':
      if (status !== 'loading' || active === null || event.request !== active) return box;
      return {
        s: { ...s, status: 'error' },
        active: null,
        failedPage: page,
        page,
      };
    case 'success': {
      if (status !== 'loading' || active === null || event.request !== active) return box;
      const merged = [...items];
      const positions = new Map(merged.map((item, i) => [item.id, i]));
      for (const item of event.items) {
        const pos = positions.get(item.id);
        if (pos === undefined) {
          positions.set(item.id, merged.length);
          merged.push(item);
        } else {
          merged[pos] = item;
        }
      }
      const stillSelected = selected !== null && positions.has(selected);
      const newSelected = stillSelected ? selected : (merged[0]?.id ?? null);
      return {
        s: { ...s, status: 'ready', more: event.more, items: merged, selected: newSelected },
        active: null,
        failedPage: null,
        page,
      };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events =>
  events.reduce(reduce, { s: initial(), active: null, failedPage: null, page: null }).s
)));
