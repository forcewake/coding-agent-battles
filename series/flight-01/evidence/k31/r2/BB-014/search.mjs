import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 * @typedef {{scope: Scope, query: string, status: 'idle'|'loading'|'ready'|'error',
 *   items: Item[], selected: string|null, more: boolean, requests: Request[],
 *   active: number|null, currentPage: number}} State
 * @typedef {{type: 'search', scope: Scope, query: string}
 *   | {type: 'next'|'retry'|'cancel'}
 *   | {type: 'move', by: -1|1}
 *   | {type: 'success', request: number, items: Item[], more: boolean}
 *   | {type: 'failure', request: number}} PickerEvent
 */

/** @returns {State} */
function initial() {
  return {
    scope: 'docs', query: '', status: 'idle', items: [], selected: null,
    more: false, requests: [], active: null, currentPage: 0,
  };
}

/** @param {State} state @param {number} page @returns {State} */
function start(state, page) {
  const request = { scope: state.scope, query: state.query, page };
  const requests = [...state.requests, request];
  return {
    ...state, status: 'loading', requests, active: requests.length,
    currentPage: page,
  };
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
      const fresh = {
        ...initial(), requests, scope: event.scope, query,
      };
      return query ? start(fresh, 1) : fresh;
    }
    case 'next':
      return status === 'ready' && state.more
        ? start(state, state.currentPage + 1)
        : state;
    case 'retry':
      return status === 'error' ? start(state, state.currentPage) : state;
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const next = index < 0
        ? (event.by === 1 ? 0 : items.length - 1)
        : (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
      if (status !== 'loading' || event.request !== state.active) return state;
      return { ...state, status: 'error', active: null };
    case 'success': {
      if (status !== 'loading' || event.request !== state.active) return state;
      const merged = items.map(item => ({ ...item }));
      const positions = new Map(merged.map((item, index) => [item.id, index]));
      for (const item of event.items) {
        const index = positions.get(item.id);
        if (index === undefined) {
          positions.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        } else {
          merged[index] = { ...merged[index], label: item.label };
        }
      }
      return {
        ...state, status: 'ready', active: null, more: event.more, items: merged,
        selected: selected ?? merged[0]?.id ?? null,
      };
    }
  }
}

/** @param {State} state */
function snapshot(state) {
  return {
    scope: state.scope,
    query: state.query,
    status: state.status,
    items: state.items,
    selected: state.selected,
    more: state.more,
    requests: state.requests,
  };
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(
  events => snapshot(events.reduce(reduce, initial())),
)));
