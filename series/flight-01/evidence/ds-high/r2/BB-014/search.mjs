import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 */

/** @returns {object} */
function initial() {
  return {
    scope: 'docs',
    query: '',
    status: 'idle',
    items: [],
    selected: null,
    more: false,
    requests: [],
    active: null,
    page: 0,
  };
}

/** @param {object} state @param {number} page @returns {object} */
function start(state, page) {
  const requests = [...state.requests, { scope: state.scope, query: state.query, page }];
  return {
    ...state,
    status: 'loading',
    requests,
    active: requests.length,
    page,
  };
}

/** @param {object} state @param {object} event @returns {object} */
function reduce(state, event) {
  switch (event.type) {
    case 'cancel':
      return { ...initial(), requests: state.requests };

    case 'search': {
      const query = event.query.trim();
      if (event.scope === state.scope && query === state.query) {
        return state;
      }
      const fresh = { ...initial(), requests: state.requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }

    case 'next':
      if (state.status === 'ready' && state.more) {
        return start(state, state.page + 1);
      }
      return state;

    case 'retry':
      if (state.status === 'error') {
        return start(state, state.page);
      }
      return state;

    case 'move': {
      if (!state.items.length) {
        return state;
      }
      let index = state.items.findIndex(item => item.id === state.selected);
      if (index === -1) {
        index = 0;
      }
      const next = (index + event.by + state.items.length) % state.items.length;
      return { ...state, selected: state.items[next].id };
    }

    case 'success':
    case 'failure': {
      if (state.active !== event.request) {
        return state;
      }
      if (event.type === 'failure') {
        return { ...state, status: 'error', active: null };
      }

      const merged = state.items.map(item => ({ ...item }));
      const positions = new Map();
      merged.forEach((item, index) => positions.set(item.id, index));
      for (const item of event.items) {
        const index = positions.get(item.id);
        if (index === undefined) {
          positions.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        } else {
          merged[index] = { ...merged[index], label: item.label };
        }
      }
      const selected = state.selected !== null
        ? state.selected
        : (merged.length ? merged[0].id : null);
      return {
        ...state,
        status: 'ready',
        more: event.more,
        items: merged,
        selected,
        active: null,
      };
    }

    default:
      return state;
  }
}

/** @param {object} state @returns {object} */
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

/** @type {unknown[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => snapshot(events.reduce(reduce, initial())))));
