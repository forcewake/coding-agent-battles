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
function runList(events) {
  /** @type {State} */
  let state = initial();
  /** @type {number|null} */
  let active = null;
  let page = 0;

  /** @param {State} s @param {number} p @returns {State} */
  const start = (s, p) => {
    const request = { scope: s.scope, query: s.query, page: p };
    const requests = [...s.requests, request];
    active = requests.length;
    page = p;
    return { ...s, status: 'loading', requests };
  };

  for (const event of events) {
    switch (event.type) {
      case 'cancel':
        active = null;
        state = { ...initial(), requests: state.requests };
        break;

      case 'search': {
        const query = event.query.trim();
        if (event.scope === state.scope && query === state.query) break;
        active = null;
        const fresh = { ...initial(), requests: state.requests, scope: event.scope, query };
        state = query ? start(fresh, 1) : fresh;
        break;
      }

      case 'next':
        if (state.status === 'ready' && state.more) {
          state = start(state, page + 1);
        }
        break;

      case 'retry':
        if (state.status === 'error') {
          state = start(state, page);
        }
        break;

      case 'move': {
        const n = state.items.length;
        if (!n) break;
        const index = state.items.findIndex(item => item.id === state.selected);
        const nextIndex = (((index + event.by) % n) + n) % n;
        state = { ...state, selected: state.items[nextIndex].id };
        break;
      }

      case 'failure':
        if (state.status === 'loading' && active !== null && event.request === active) {
          active = null;
          state = { ...state, status: 'error' };
        }
        break;

      case 'success': {
        if (state.status !== 'loading' || active === null || event.request !== active) break;
        active = null;
        const merged = state.items.map(item => ({ id: item.id, label: item.label }));
        const positions = new Map(merged.map((item, idx) => [item.id, idx]));
        for (const item of event.items) {
          if (positions.has(item.id)) {
            merged[positions.get(item.id)] = { id: item.id, label: item.label };
          } else {
            positions.set(item.id, merged.length);
            merged.push({ id: item.id, label: item.label });
          }
        }
        const selected = state.selected !== null
          ? state.selected
          : (merged.length ? merged[0].id : null);
        state = { ...state, status: 'ready', more: event.more, items: merged, selected };
        break;
      }
    }
  }
  return state;
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(runList)));
