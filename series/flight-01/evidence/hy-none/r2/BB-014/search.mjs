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

/** @param {State} state @param {number} page @returns {State} */
function start(state, page) {
  const request = { scope: state.scope, query: state.query, page };
  return { ...state, status: 'loading', requests: [...state.requests, request] };
}

/** @param {State} state @param {PickerEvent} event @returns {State} */
function reduce(state, event) {
  const { requests, items, selected, status } = state;
  switch (event.type) {
    case 'cancel':
      return { ...initial(), requests };
    case 'search': {
      const query = event.query.trim();
      if (event.scope === state.scope && query === state.query) return state;
      const fresh = { ...initial(), requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }
    case 'next':
      if (status !== 'ready' || !state.more) return state;
      return start(state, requests[requests.length - 1].page + 1);
    case 'retry':
      if (status !== 'error') return state;
      return start(state, requests[requests.length - 1].page);
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const base = index < 0 ? (event.by > 0 ? -1 : 0) : index;
      const next = (base + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
      if (status !== 'loading' || event.request !== requests.length) return state;
      return { ...state, status: 'error' };
    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      const merged = items.map(item => ({ ...item }));
      const position = new Map(merged.map((item, i) => [item.id, i]));
      for (const item of event.items) {
        const at = position.get(item.id);
        if (at === undefined) {
          position.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        } else {
          merged[at].label = item.label;
        }
      }
      return {
        ...state,
        status: 'ready',
        more: event.more,
        items: merged,
        selected: selected ?? merged[0]?.id ?? null,
      };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
