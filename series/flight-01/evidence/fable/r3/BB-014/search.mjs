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
function run(events) {
  /** @type {Request[]} */
  const requests = [];
  /** @type {Scope} */
  let scope = 'docs';
  let query = '';
  /** @type {State['status']} */
  let status = 'idle';
  /** @type {Item[]} */
  let items = [];
  /** @type {string|null} */
  let selected = null;
  let more = false;

  /** Position of each item ID in `items`. @type {Map<string, number>} */
  let positions = new Map();
  /** Number of the one request whose completion still counts. @type {number|null} */
  let active = null;
  /** Page of the request that is in flight or that failed last. */
  let page = 0;
  /** Last page received for the current scope and query. */
  let loaded = 0;

  /** @param {number} nextPage */
  const start = nextPage => {
    requests.push({ scope, query, page: nextPage });
    active = requests.length;
    page = nextPage;
    status = 'loading';
  };

  // Drops the active request and all results. History is kept.
  const clear = () => {
    status = 'idle';
    items = [];
    positions = new Map();
    selected = null;
    more = false;
    active = null;
    page = 0;
    loaded = 0;
  };

  for (const event of events) {
    switch (event.type) {
      case 'search': {
        const trimmed = event.query.trim();
        if (event.scope === scope && trimmed === query) break;
        clear();
        scope = event.scope;
        query = trimmed;
        if (trimmed !== '') start(1);
        break;
      }
      case 'next':
        if (status === 'ready' && more) start(loaded + 1);
        break;
      case 'retry':
        if (status === 'error') start(page);
        break;
      case 'cancel':
        clear();
        scope = 'docs';
        query = '';
        break;
      case 'move': {
        if (!items.length) break;
        const at = selected === null ? undefined : positions.get(selected);
        let next;
        if (at === undefined) next = event.by > 0 ? 0 : items.length - 1;
        else next = (at + event.by + items.length) % items.length;
        selected = items[next].id;
        break;
      }
      case 'success': {
        if (active === null || event.request !== active) break;
        active = null;
        loaded = page;
        status = 'ready';
        more = event.more;
        for (const { id, label } of event.items) {
          const at = positions.get(id);
          if (at === undefined) {
            positions.set(id, items.length);
            items.push({ id, label });
          } else {
            items[at] = { id, label };
          }
        }
        if (selected === null && items.length) selected = items[0].id;
        break;
      }
      case 'failure':
        if (active === null || event.request !== active) break;
        active = null;
        status = 'error';
        break;
    }
  }
  return { scope, query, status, items, selected, more, requests };
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
