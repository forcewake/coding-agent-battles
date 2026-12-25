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

/** @param {PickerEvent[]} events @returns {State} */
function snapshot(events) {
  /** @type {Request[]} */
  const requests = [];
  const positions = new Map();

  /** @param {Scope} scope @param {string} query @returns {State} */
  function reset(scope = 'docs', query = '') {
    positions.clear();
    return { scope, query, status: 'idle', items: [], selected: null, more: false, requests };
  }

  let state = reset();

  function start(page) {
    requests.push({ scope: state.scope, query: state.query, page });
    state.status = 'loading';
  }

  for (const event of events) {
    const { items, selected, status } = state;
    switch (event.type) {
      case 'cancel':
        state = reset();
        break;
      case 'search': {
        const query = event.query.trim();
        if (event.scope === state.scope && query === state.query) break;
        state = reset(event.scope, query);
        if (query) start(1);
        break;
      }
      case 'next':
        if (status === 'ready' && state.more) start(requests.at(-1).page + 1);
        break;
      case 'retry':
        if (status === 'error') start(requests.at(-1).page);
        break;
      case 'move': {
        if (!items.length) break;
        const next = (positions.get(selected) + event.by + items.length) % items.length;
        state.selected = items[next].id;
        break;
      }
      case 'failure':
      case 'success': {
        // Only the last request can be active, and only while loading.
        if (status !== 'loading' || event.request !== requests.length) break;
        if (event.type === 'failure') {
          state.status = 'error';
          break;
        }
        for (const item of event.items) {
          if (!positions.has(item.id)) positions.set(item.id, items.length);
          items[positions.get(item.id)] = item;
        }
        state.status = 'ready';
        state.more = event.more;
        state.selected = selected ?? items[0]?.id ?? null;
        break;
      }
    }
  }
  return state;
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(snapshot)));
