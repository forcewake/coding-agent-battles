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
      // Discard the active request; everything but history resets.
      return { ...initial(), requests };
    case 'search': {
      const query = event.query.trim();
      // Ignore an unchanged scope and trimmed query, in every status.
      if (event.scope === state.scope && query === state.query) return state;
      const fresh = { ...initial(), requests, scope: event.scope, query };
      return query ? start(fresh, 1) : fresh;
    }
    case 'next': {
      if (status !== 'ready' || !state.more) return state;
      // The page after the one that most recently started (and succeeded).
      return start(state, requests[requests.length - 1].page + 1);
    }
    case 'retry': {
      if (status !== 'error') return state;
      // The failed page again, under a fresh request number.
      return start(state, requests[requests.length - 1].page);
    }
    case 'move': {
      // Works in every status, wrapping at both ends.
      if (!items.length) return state;
      const index = items.findIndex(item => item.id === selected);
      if (index === -1) return state;
      const next = (index + event.by + items.length) % items.length;
      return { ...state, selected: items[next].id };
    }
    case 'failure':
    case 'success': {
      // The active request is the newest history entry; only its first
      // completion counts, whatever later events claim to repeat.
      if (status !== 'loading' || event.request !== requests.length) return state;
      if (event.type === 'failure') return { ...state, status: 'error' };
      const merged = [...items];
      const at = new Map(merged.map((item, i) => [item.id, i]));
      for (const item of event.items) {
        const where = at.get(item.id);
        if (where === undefined) {
          at.set(item.id, merged.length);
          merged.push(item);
        } else {
          merged[where] = item; // repeated ID updates the label in place
        }
      }
      // Keep the selected ID; otherwise select the first item if present.
      const keep = selected ?? (merged.length ? merged[0].id : null);
      return { ...state, status: 'ready', more: event.more, items: merged, selected: keep };
    }
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initial()))));
