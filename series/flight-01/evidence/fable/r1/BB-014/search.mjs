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
  /** @type {Scope} */
  let scope = 'docs';
  let query = '';
  /** @type {State['status']} */
  let status = 'idle';
  /** @type {Item[]} */
  let items = [];
  /** @type {Map<string, number>} position of each item ID in `items` */
  let positions = new Map();
  let selected = -1; // index into `items`, which only grows until a reset
  let more = false;
  /** @type {Request[]} */
  const requests = [];
  let active = 0; // request number still awaited, 0 when none
  let page = 0;   // page of the latest request for the current scope and query

  const reset = () => {
    status = 'idle';
    items = [];
    positions = new Map();
    selected = -1;
    more = false;
    active = 0;
    page = 0;
  };

  /** @param {number} wanted */
  const start = wanted => {
    requests.push({ scope, query, page: wanted });
    active = requests.length;
    page = wanted;
    status = 'loading';
  };

  for (const event of events) {
    switch (event.type) {
      case 'cancel':
        reset();
        scope = 'docs';
        query = '';
        break;
      case 'search': {
        const trimmed = event.query.trim();
        if (event.scope === scope && trimmed === query) break;
        reset();
        scope = event.scope;
        query = trimmed;
        if (trimmed) start(1);
        break;
      }
      case 'next':
        if (status === 'ready' && more) start(page + 1);
        break;
      case 'retry':
        if (status === 'error') start(page);
        break;
      case 'move': {
        const count = items.length;
        if (!count) break;
        if (selected < 0) selected = event.by > 0 ? 0 : count - 1;
        else selected = (((selected + event.by) % count) + count) % count;
        break;
      }
      case 'failure':
        if (status !== 'loading' || event.request !== active) break;
        active = 0;
        status = 'error';
        break;
      case 'success': {
        if (status !== 'loading' || event.request !== active) break;
        active = 0;
        status = 'ready';
        more = event.more;
        for (const { id, label } of event.items) {
          const position = positions.get(id);
          if (position === undefined) {
            positions.set(id, items.length);
            items.push({ id, label });
          } else {
            items[position].label = label;
          }
        }
        if (selected < 0 && items.length) selected = 0;
        break;
      }
    }
  }

  return { scope, query, status, items, selected: selected < 0 ? null : items[selected].id, more, requests };
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
