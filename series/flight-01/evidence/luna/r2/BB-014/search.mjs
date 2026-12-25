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
      const last = state.requests[state.requests.length - 1];
      return start(state, last.page + 1);
    }
    case 'retry': {
      if (state.status !== 'error') return state;
      const last = state.requests[state.requests.length - 1];
      return start(state, last.page);
    }
    case 'move': {
      if (!state.items.length) return state;
      const index = state.items.findIndex(item => item.id === state.selected);
      const current = index < 0 ? 0 : index;
      const next = (current + event.by + state.items.length) % state.items.length;
      return { ...state, selected: state.items[next].id };
    }
    case 'failure':
    case 'success': {
      const activeRequest = state.requests.length;
      if (state.status !== 'loading' || event.request !== activeRequest) return state;
      if (event.type === 'failure') return { ...state, status: 'error' };

      const merged = [...state.items];
      const positions = new Map(merged.map((item, index) => [item.id, index]));
      for (const item of event.items) {
        if (positions.has(item.id)) {
          merged[positions.get(item.id)] = item;
        } else {
          positions.set(item.id, merged.length);
          merged.push(item);
        }
      }
      const selected = state.selected !== null && positions.has(state.selected)
        ? state.selected
        : (merged[0]?.id ?? null);
      return { ...state, status: 'ready', more: event.more, items: merged, selected };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
