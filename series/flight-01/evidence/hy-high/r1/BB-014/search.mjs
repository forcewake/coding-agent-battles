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

/** @returns {{active: number|null, page: number|null, done: boolean, failedPage: number|null}} */
function meta() {
  return { active: null, page: null, done: false, failedPage: null };
}

/**
 * @param {State} state
 * @param {number} page
 * @param {ReturnType<typeof meta>} m
 * @returns {State}
 */
function start(state, page, m) {
  m.active = state.requests.length + 1;
  m.page = page;
  m.done = false;
  m.failedPage = null;
  return {
    ...state,
    status: 'loading',
    requests: [...state.requests, { scope: state.scope, query: state.query, page }],
  };
}

/**
 * @param {State} state
 * @param {PickerEvent} event
 * @param {ReturnType<typeof meta>} m
 * @returns {State}
 */
function reduce(state, event, m) {
  const { requests, items, selected, status } = state;
  switch (event.type) {
    case 'cancel':
      m.active = null;
      m.page = null;
      m.done = false;
      m.failedPage = null;
      return { ...initial(), requests };
    case 'search': {
      const query = event.query.trim();
      if (event.scope === state.scope && query === state.query) return state;
      m.active = null;
      m.page = null;
      m.done = false;
      m.failedPage = null;
      const fresh = { ...initial(), requests, scope: event.scope, query };
      return query ? start(fresh, 1, m) : fresh;
    }
    case 'next':
      return status === 'ready' && state.more
        ? start(state, m.page + 1, m)
        : state;
    case 'retry':
      return status === 'error' && m.failedPage !== null
        ? start(state, m.failedPage, m)
        : state;
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const next = index === -1
        ? (event.by === 1 ? 0 : items.length - 1)
        : (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
    case 'success': {
      if (status !== 'loading' || m.done || event.request !== m.active) return state;
      m.done = true;
      if (event.type === 'failure') {
        m.failedPage = m.page;
        return { ...state, status: 'error' };
      }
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
        selected: selected ?? merged[0]?.id ?? null,
      };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => {
  const m = meta();
  return events.reduce((state, event) => reduce(state, event, m), initial());
})));
