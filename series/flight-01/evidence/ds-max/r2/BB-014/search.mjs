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

/** @param {Item[]} current @param {Item[]} incoming @returns {Item[]} */
function mergeItems(current, incoming) {
  const items = current.map(item => ({ id: item.id, label: item.label }));
  const indexById = new Map();
  for (let index = 0; index < items.length; index += 1) {
    indexById.set(items[index].id, index);
  }
  for (const item of incoming) {
    const existing = indexById.get(item.id);
    if (existing === undefined) {
      indexById.set(item.id, items.length);
      items.push({ id: item.id, label: item.label });
    } else {
      items[existing] = { id: items[existing].id, label: item.label };
    }
  }
  return items;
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
      if (status !== 'ready' || !state.more || requests.length === 0) return state;
      const last = requests[requests.length - 1];
      return start(state, last.page + 1);
    }

    case 'retry': {
      if (status !== 'error' || requests.length === 0) return state;
      const last = requests[requests.length - 1];
      return start(state, last.page);
    }

    case 'move': {
      if (items.length === 0) return state;
      const index = items.findIndex(item => item.id === selected);
      if (index < 0) return state;
      const next = (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }

    case 'failure': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      return { ...state, status: 'error' };
    }

    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      const merged = mergeItems(items, event.items);
      let nextSelected = selected;
      if (nextSelected === null && merged.length > 0) {
        nextSelected = merged[0].id;
      }
      return {
        ...state,
        status: 'ready',
        more: event.more,
        items: merged,
        selected: nextSelected,
      };
    }

    default:
      return state;
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
