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

/** Append new IDs; repeated IDs take the latest label in place.
 * @param {Item[]} items @param {Item[]} incoming @returns {Item[]} */
function merge(items, incoming) {
  const byId = new Map(items.map(item => [item.id, item]));
  for (const item of incoming) byId.set(item.id, item);
  return [...byId.values()];
}

/** @param {State} state @param {PickerEvent} event @returns {State} */
function reduce(state, event) {
  // While loading, the active request is always the newest one in the history.
  // When ready or in error, the newest request is the one that just completed.
  const { requests, items, selected, status } = state;
  switch (event.type) {
    case 'cancel':
      return { ...initial(), requests };
    case 'search': {
      const query = event.query.trim();
      if (query === state.query && event.scope === state.scope) return state;
      const fresh = { ...initial(), requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }
    case 'next':
      return status === 'ready' && state.more ? start(state, requests[requests.length - 1].page + 1) : state;
    case 'retry':
      return status === 'error' ? start(state, requests[requests.length - 1].page) : state;
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const next = (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      if (event.type === 'failure') return { ...state, status: 'error' };

      const merged = merge(items, event.items);
      return { ...state, status: 'ready', more: event.more, items: merged,
        selected: selected ?? merged[0]?.id ?? null };
    }
    default:
      return state;
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
