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

/** @param {Request[]} requests @returns {State} */
function initial(requests) {
  return { scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests };
}

/** @param {PickerEvent[]} events @returns {State} */
function run(events) {
  /** @type {Request[]} History for the whole list. It survives every reset. */
  const requests = [];
  let state = initial(requests);
  /** One-based number of the request still awaited, or 0 when there is none. */
  let active = 0;
  /** @type {Map<string, number>} Item id to its position in state.items. */
  let positions = new Map();

  const reset = () => {
    state = initial(requests);
    active = 0;
    positions = new Map();
  };

  /** @param {number} page */
  const start = page => {
    requests.push({ scope: state.scope, query: state.query, page });
    state.status = 'loading';
    active = requests.length;
  };

  // In ready and error the newest request is the one that just completed,
  // because starting any later request would have changed the status.
  const lastPage = () => requests[requests.length - 1].page;

  for (const event of events) {
    switch (event.type) {
      case 'cancel':
        reset();
        break;
      case 'search': {
        const query = event.query.trim();
        if (event.scope === state.scope && query === state.query) break;
        reset();
        state.scope = event.scope;
        state.query = query;
        if (query !== '') start(1);
        break;
      }
      case 'next':
        if (state.status === 'ready' && state.more) start(lastPage() + 1);
        break;
      case 'retry':
        if (state.status === 'error') start(lastPage());
        break;
      case 'move': {
        const count = state.items.length;
        if (!count) break;
        const index = positions.get(state.selected);
        const next = index === undefined
          ? (event.by > 0 ? 0 : count - 1)
          : (index + event.by + count) % count;
        state.selected = state.items[next].id;
        break;
      }
      case 'failure':
        if (!active || event.request !== active) break;
        active = 0;
        state.status = 'error';
        break;
      case 'success': {
        if (!active || event.request !== active) break;
        active = 0;
        state.status = 'ready';
        state.more = event.more;
        for (const { id, label } of event.items) {
          const index = positions.get(id);
          if (index === undefined) {
            positions.set(id, state.items.length);
            state.items.push({ id, label });
          } else {
            state.items[index].label = label;
          }
        }
        if (state.selected === null && state.items.length) state.selected = state.items[0].id;
        break;
      }
      default:
        break;
    }
  }
  return state;
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
