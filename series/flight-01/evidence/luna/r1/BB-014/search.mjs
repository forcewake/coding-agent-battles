import { readFileSync } from 'node:fs';

function initial() {
  return { scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests: [] };
}

function start(state, page) {
  const request = { scope: state.scope, query: state.query, page };
  return { ...state, status: 'loading', requests: [...state.requests, request] };
}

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
    case 'next':
      return status === 'ready' && state.more
        ? start(state, requests[requests.length - 1].page + 1)
        : state;
    case 'retry':
      return status === 'error'
        ? start(state, requests[requests.length - 1].page)
        : state;
    case 'move': {
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      const next = index < 0
        ? (event.by > 0 ? 0 : items.length - 1)
        : (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
    case 'success': {
      if (status !== 'loading' || event.request !== requests.length) return state;
      if (event.type === 'failure') return { ...state, status: 'error' };
      const merged = [...items];
      for (const item of event.items) {
        const index = merged.findIndex(existing => existing.id === item.id);
        if (index < 0) merged.push(item);
        else merged[index] = item;
      }
      const nextSelected = selected !== null && merged.some(item => item.id === selected)
        ? selected : (merged[0]?.id ?? null);
      return { ...state, status: 'ready', more: event.more, items: merged, selected: nextSelected };
    }
  }
  return state;
}

const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
