import { readFileSync } from 'node:fs';

function initial() {
  return { scope: 'docs', query: '', status: 'idle', items: [], selected: null,
    more: false, requests: [], active: null };
}

function start(state, page) {
  const request = { scope: state.scope, query: state.query, page };
  const requests = [...state.requests, request];
  return { ...state, status: 'loading', requests, active: requests.length };
}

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
    case 'next':
      if (state.status !== 'ready' || !state.more) return state;
      return start(state, state.requests[state.requests.length - 1].page + 1);
    case 'retry':
      if (state.status !== 'error') return state;
      return start(state, state.requests[state.requests.length - 1].page);
    case 'move': {
      if (!state.items.length) return state;
      const index = state.items.findIndex(item => item.id === state.selected);
      const current = index < 0 ? 0 : index;
      const next = (current + event.by + state.items.length) % state.items.length;
      return { ...state, selected: state.items[next].id };
    }
    case 'failure':
      if (state.status !== 'loading' || event.request !== state.active) return state;
      return { ...state, status: 'error', active: null };
    case 'success': {
      if (state.status !== 'loading' || event.request !== state.active) return state;
      const items = state.items.map(item => ({ ...item }));
      const indexes = new Map(items.map((item, index) => [item.id, index]));
      for (const item of event.items) {
        if (indexes.has(item.id)) items[indexes.get(item.id)] = item;
        else {
          indexes.set(item.id, items.length);
          items.push(item);
        }
      }
      return { ...state, status: 'ready', more: event.more, items,
        selected: state.selected !== null && indexes.has(state.selected)
          ? state.selected : (items[0]?.id ?? null), active: null };
    }
    default:
      return state;
  }
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
const output = lists.map(events => {
  const state = events.reduce(reduce, initial());
  const { active, ...snapshot } = state;
  return snapshot;
});
console.log(JSON.stringify(output));
