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

/** @param {PickerEvent[]} events @returns {State} */
function run(events) {
  let state = initial();
  let active = null;
  let activePage = null;
  let currentPage = 0;
  let failedPage = null;

  /** @param {number} page */
  function start(page) {
    const request = { scope: state.scope, query: state.query, page };
    const requests = [...state.requests, request];
    state = { ...state, status: 'loading', requests };
    active = requests.length;
    activePage = page;
  }

  for (const event of events) {
    switch (event.type) {
      case 'search': {
        const query = event.query.trim();
        if (event.scope === state.scope && query === state.query) break;
        active = null;
        activePage = null;
        currentPage = 0;
        failedPage = null;
        state = {
          scope: event.scope,
          query,
          status: 'idle',
          items: [],
          selected: null,
          more: false,
          requests: state.requests,
        };
        if (query) start(1);
        break;
      }
      case 'next':
        if (state.status === 'ready' && state.more) start(currentPage + 1);
        break;
      case 'retry':
        if (state.status === 'error' && failedPage !== null) start(failedPage);
        break;
      case 'cancel':
        active = null;
        activePage = null;
        currentPage = 0;
        failedPage = null;
        state = { ...initial(), requests: state.requests };
        break;
      case 'move': {
        if (!state.items.length) break;
        const index = state.items.findIndex(item => item.id === state.selected);
        const base = index < 0 ? (event.by > 0 ? -1 : state.items.length) : index;
        const next = ((base + event.by) % state.items.length + state.items.length) % state.items.length;
        state = { ...state, selected: state.items[next].id };
        break;
      }
      case 'failure':
        if (active !== null && state.status === 'loading' && event.request === active) {
          failedPage = activePage;
          active = null;
          activePage = null;
          state = { ...state, status: 'error' };
        }
        break;
      case 'success': {
        if (active === null || state.status !== 'loading' || event.request !== active) break;
        const merged = state.items.map(item => ({ id: item.id, label: item.label }));
        const positions = new Map(merged.map((item, index) => [item.id, index]));
        for (const incoming of event.items) {
          if (positions.has(incoming.id)) {
            merged[positions.get(incoming.id)] = { id: incoming.id, label: incoming.label };
          } else {
            positions.set(incoming.id, merged.length);
            merged.push({ id: incoming.id, label: incoming.label });
          }
        }
        currentPage = activePage;
        active = null;
        activePage = null;
        state = {
          ...state,
          status: 'ready',
          items: merged,
          more: event.more,
          selected: state.selected === null ? (merged[0]?.id ?? null) : state.selected,
        };
        break;
      }
    }
  }
  return state;
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
