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
    case 'next': {
      if (status !== 'ready' || !state.more) return state;
      const page = (requests[requests.length - 1]?.page ?? 0) + 1;
      return start(state, page);
    }
    case 'retry': {
      if (status !== 'error') return state;
      const page = requests[requests.length - 1]?.page ?? 1;
      return start(state, page);
    }
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      let next;
      if (index === -1) {
        next = event.by > 0 ? 0 : items.length - 1;
      } else {
        next = (index + event.by + items.length) % items.length;
      }
      return { ...state, selected: items[next].id };
    }
    case 'failure':
    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      if (event.type === 'failure') return { ...state, status: 'error' };

      const merged = items.map(item => ({ ...item }));
      const indexById = new Map(merged.map((item, index) => [item.id, index]));
      for (const item of event.items) {
        const existing = indexById.get(item.id);
        if (existing !== undefined) {
          merged[existing] = { id: item.id, label: item.label };
        } else {
          indexById.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        }
      }
      const nextSelected = selected !== null ? selected : (merged[0]?.id ?? null);
      return { ...state, status: 'ready', more: event.more, items: merged, selected: nextSelected };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
