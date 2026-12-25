import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 * @typedef {{scope: Scope, query: string, status: 'idle'|'loading'|'ready'|'error',
 *   items: Item[], selected: string|null, more: boolean, requests: Request[]}} Snapshot
 * @typedef {{type: 'search', scope: Scope, query: string}
 *   | {type: 'next'|'retry'|'cancel'}
 *   | {type: 'move', by: -1|1}
 *   | {type: 'success', request: number, items: Item[], more: boolean}
 *   | {type: 'failure', request: number}} PickerEvent
 */

/** @param {PickerEvent[]} events @returns {Snapshot} */
function runPicker(events) {
  /** @type {Scope} */
  let scope = 'docs';
  let query = '';
  /** @type {'idle'|'loading'|'ready'|'error'} */
  let status = 'idle';
  /** @type {Item[]} */
  let items = [];
  /** @type {Map<string, number>} */
  let indexById = new Map();
  /** @type {string|null} */
  let selected = null;
  let more = false;
  /** @type {Request[]} */
  const requests = [];
  /** @type {number|null} */
  let activeRequest = null;
  let currentPage = 0;

  /** @param {number} page */
  function startRequest(page) {
    requests.push({ scope, query, page });
    status = 'loading';
    activeRequest = requests.length;
    currentPage = page;
  }

  for (const event of events) {
    switch (event.type) {
      case 'cancel': {
        scope = 'docs';
        query = '';
        status = 'idle';
        items = [];
        indexById = new Map();
        selected = null;
        more = false;
        activeRequest = null;
        currentPage = 0;
        break;
      }

      case 'search': {
        const nextScope = event.scope;
        const nextQuery = event.query.trim();
        if (nextScope === scope && nextQuery === query) {
          break;
        }
        scope = nextScope;
        query = nextQuery;
        status = 'idle';
        items = [];
        indexById = new Map();
        selected = null;
        more = false;
        activeRequest = null;
        currentPage = 0;
        if (query.length > 0) {
          startRequest(1);
        }
        break;
      }

      case 'next': {
        if (status === 'ready' && more) {
          startRequest(currentPage + 1);
        }
        break;
      }

      case 'retry': {
        if (status === 'error') {
          startRequest(currentPage);
        }
        break;
      }

      case 'move': {
        const len = items.length;
        if (len === 0 || selected === null) {
          break;
        }
        const index = indexById.get(selected);
        if (index === undefined) {
          break;
        }
        const nextIndex = ((index + event.by) % len + len) % len;
        selected = items[nextIndex].id;
        break;
      }

      case 'failure': {
        if (activeRequest === null || event.request !== activeRequest) {
          break;
        }
        status = 'error';
        activeRequest = null;
        break;
      }

      case 'success': {
        if (activeRequest === null || event.request !== activeRequest) {
          break;
        }
        status = 'ready';
        more = event.more;
        activeRequest = null;
        for (const item of event.items) {
          const existingIndex = indexById.get(item.id);
          if (existingIndex !== undefined) {
            items[existingIndex] = { id: item.id, label: item.label };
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

      default:
        break;
    }
  }

  return {
    scope,
    query,
    status,
    items,
    selected,
    more,
    requests,
  };
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(runPicker)));
