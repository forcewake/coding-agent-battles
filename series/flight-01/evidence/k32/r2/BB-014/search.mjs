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
  switch (event.type) {
    case 'cancel':
      return { ...initial(), requests: state.requests };

    case 'search': {
      const query = event.query.trim();
      if (event.scope === state.scope && query === state.query) return state;
      const fresh = { ...initial(), requests: state.requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }

    case 'next': {
      if (state.status !== 'ready' || !state.more) return state;
      const lastPage = state.requests[state.requests.length - 1].page;
      return start(state, lastPage + 1);
    }

    case 'retry': {
      if (state.status !== 'error') return state;
      const failedPage = state.requests[state.requests.length - 1].page;
      return start(state, failedPage);
    }

    case 'move': {
      const items = state.items;
      const len = items.length;
      if (!len) return state;
      const index = items.findIndex(item => item.id === state.selected);
      const base = index < 0 ? 0 : index;
      const next = (((base + event.by) % len) + len) % len;
      return { ...state, selected: items[next].id };
    }

    case 'failure': {
      if (state.status !== 'loading' || event.request !== state.requests.length) return state;
      return { ...state, status: 'error' };
    }

    case 'success': {
      if (state.status !== 'loading' || event.request !== state.requests.length) return state;

      const merged = state.items.map(item => ({ id: item.id, label: item.label }));
      const positions = new Map();
      merged.forEach((item, idx) => positions.set(item.id, idx));

      for (const item of event.items) {
        const existing = positions.get(item.id);
        if (existing !== undefined) {
          merged[existing] = { id: item.id, label: item.label };
        } else {
          positions.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        }
      }

      const selected = state.selected !== null
        ? state.selected
        : (merged.length ? merged[0].id : null);

      return { ...state, status: 'ready', more: event.more, items: merged, selected };
    }
  }
  return state;
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
