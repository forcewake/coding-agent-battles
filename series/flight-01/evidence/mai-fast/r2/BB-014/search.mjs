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
      if (query === state.query && event.scope === state.scope) return state;

      const fresh = { ...initial(), requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }

    case 'next': {
      if (status !== 'ready' || !state.more) return state;
      const activePage = requests.length ? requests[requests.length - 1].page : 0;
      return start(state, activePage + 1);
    }

    case 'retry': {
      if (status !== 'error' || requests.length === 0) return state;
      const failedPage = requests[requests.length - 1].page;
      return start(state, failedPage);
    }

    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      if (index < 0) {
        return { ...state, selected: event.by > 0 ? items[0].id : items[items.length - 1].id };
      }
      const next = (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }

    case 'failure':
      if (status !== 'loading' || event.request !== requests.length) return state;
      return { ...state, status: 'error' };

    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;

      const merged = [...items];
      const positions = new Map();
      for (let index = 0; index < merged.length; index += 1) {
        positions.set(merged[index].id, index);
      }

      for (const item of event.items) {
        const position = positions.get(item.id);
        if (position === undefined) {
          positions.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        } else {
          merged[position] = { id: item.id, label: item.label };
        }
      }

      const nextSelected = selected ?? (merged.length ? merged[0].id : null);
      return { ...state, status: 'ready', more: event.more, items: merged, selected: nextSelected };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
