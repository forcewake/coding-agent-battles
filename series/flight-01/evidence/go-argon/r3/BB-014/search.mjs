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
function runPicker(events) {
  /** @type {Scope} */
  let scope = 'docs';
  let query = '';
  /** @type {'idle'|'loading'|'ready'|'error'} */
  let status = 'idle';
  /** @type {Item[]} */
  let items = [];
  /** @type {Map<string, number>} */
  const indexById = new Map();
  /** @type {string|null} */
  let selected = null;
  let more = false;
  /** @type {Request[]} */
  const requests = [];

  /** @type {number|null} */
  let activeRequest = null;
  let currentPage = 0;

  /** @param {number} page */
  function startPage(page) {
    currentPage = page;
    status = 'loading';
    requests.push({ scope, query, page });
    activeRequest = requests.length;
  }

  for (const event of events) {
    switch (event.type) {
      case 'cancel': {
        activeRequest = null;
        currentPage = 0;
        scope = 'docs';
        query = '';
        status = 'idle';
        items = [];
        indexById.clear();
        selected = null;
        more = false;
        break;
      }
      case 'search': {
        const nextQuery = event.query.trim();
        const nextScope = event.scope;
        if (nextScope === scope && nextQuery === query) break;
        activeRequest = null;
        currentPage = 0;
        scope = nextScope;
        query = nextQuery;
        status = 'idle';
        items = [];
        indexById.clear();
        selected = null;
        more = false;
        if (query.length > 0) {
          startPage(1);
        }
        break;
      }
      case 'next': {
        if (status === 'ready' && more) {
          startPage(currentPage + 1);
        }
        break;
      }
      case 'retry': {
        if (status === 'error') {
          startPage(currentPage);
        }
        break;
      }
      case 'move': {
        if (items.length === 0) break;
        const index = indexById.get(/** @type {string} */ (selected)) ?? 0;
        const next = (index + event.by + items.length) % items.length;
        selected = items[next].id;
        break;
      }
      case 'failure': {
        if (activeRequest === null || event.request !== activeRequest) break;
        activeRequest = null;
        status = 'error';
        break;
      }
      case 'success': {
        if (activeRequest === null || event.request !== activeRequest) break;
        activeRequest = null;
        status = 'ready';
        more = event.more;
        for (const item of event.items) {
          const existing = indexById.get(item.id);
          if (existing !== undefined) {
            items[existing] = { id: item.id, label: item.label };
          } else {
            indexById.set(item.id, items.length);
            items.push({ id: item.id, label: item.label });
          }
        }
        if (selected === null && items.length > 0) {
          selected = items[0].id;
        }
        break;
      }
    }
  }

  return { scope, query, status, items, selected, more, requests };
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(runPicker)));
