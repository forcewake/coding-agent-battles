import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 * @typedef {{scope: Scope, query: string, status: 'idle'|'loading'|'ready'|'error',
 *   items: Item[], selected: string|null, more: boolean, requests: Request[],
 *   active: number|null}} State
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
    more: false, requests: [], active: null,
  };
}

/** @param {State} state @returns {State} */
function reset(state) {
  return { ...initial(), requests: state.requests };
}

/** @param {State} state @param {number} page @returns {State} */
function start(state, page) {
  const request = { scope: state.scope, query: state.query, page };
  const requests = [...state.requests, request];
  return { ...state, status: 'loading', requests, active: requests.length };
}

/** @param {State} state @param {PickerEvent} event @returns {State} */
function reduce(state, event) {
  const { requests, items, selected, status, active } = state;
  switch (event.type) {
    case 'cancel':
      return reset(state);
    case 'search': {
      const query = event.query.trim();
      if (event.scope === state.scope && query === state.query) return state;
      const fresh = { ...reset(state), scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }
    case 'next': {
      if (status !== 'ready' || !state.more) return state;
      const last = requests[requests.length - 1];
      return start(state, last.page + 1);
    }
    case 'retry': {
      if (status !== 'error' || active === null) return state;
      const failed = requests[active - 1];
      return start(state, failed.page);
    }
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const base = index < 0 ? (event.by > 0 ? -1 : 0) : index;
      const next = (base + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
      return status === 'loading' && event.request === active
        ? { ...state, status: 'error' }
        : state;
    case 'success': {
      if (status !== 'loading' || event.request !== active) return state;
      const merged = [...items];
      const positions = new Map(merged.map((item, i) => [item.id, i]));
      for (const item of event.items) {
        const at = positions.get(item.id);
        if (at === undefined) {
          positions.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        } else {
          merged[at] = { id: item.id, label: item.label };
        }
      }
      return {
        ...state,
        status: 'ready',
        more: event.more,
        items: merged,
        selected: selected === null ? (merged[0]?.id ?? null) : selected,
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
console.log(JSON.stringify(lists.map(events => snapshot(events.reduce(reduce, initial())))));
