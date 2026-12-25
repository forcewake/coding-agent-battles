import { readFileSync } from 'node:fs';

/**
 * @typedef {'docs'|'people'} Scope
 * @typedef {{id: string, label: string}} Item
 * @typedef {{scope: Scope, query: string, page: number}} Request
 * @typedef {{scope: Scope, query: string, status: 'idle'|'loading'|'ready'|'error',
 *   items: Item[], selected: string|null, more: boolean, requests: Request[]}} Snapshot
 * @typedef {{snap: Snapshot, activeRequest: number|null, loadedPage: number, pendingPage: number|null}} FullState
 * @typedef {{type: 'search', scope: Scope, query: string}
 *   | {type: 'next'|'retry'|'cancel'}
 *   | {type: 'move', by: -1|1}
 *   | {type: 'success', request: number, items: Item[], more: boolean}
 *   | {type: 'failure', request: number}} PickerEvent
 */

/** @returns {Snapshot} */
function initialSnapshot() {
  return {
    scope: 'docs',
    query: '',
    status: 'idle',
    items: [],
    selected: null,
    more: false,
    requests: [],
  };
}

/** @returns {FullState} */
function initialState() {
  return {
    snap: initialSnapshot(),
    activeRequest: null,
    loadedPage: 0,
    pendingPage: null,
  };
}

/**
 * @param {FullState} state
 * @param {number} page
 * @returns {FullState}
 */
function startRequest(state, page) {
  const { snap } = state;
  const request = { scope: snap.scope, query: snap.query, page };
  const requests = [...snap.requests, request];
  return {
    ...state,
    snap: { ...snap, status: 'loading', requests },
    activeRequest: requests.length,
    pendingPage: page,
  };
}

/**
 * @param {FullState} state
 * @param {PickerEvent} event
 * @returns {FullState}
 */
function reduce(state, event) {
  const { snap, activeRequest, loadedPage, pendingPage } = state;
  const { status, items, selected, requests } = snap;

  switch (event.type) {
    case 'cancel':
      return {
        snap: { ...initialSnapshot(), requests },
        activeRequest: null,
        loadedPage: 0,
        pendingPage: null,
      };

    case 'search': {
      const scope = event.scope;
      const query = event.query.trim();
      if (scope === snap.scope && query === snap.query) {
        return state;
      }
      const resetState = {
        snap: { ...initialSnapshot(), scope, query, requests },
        activeRequest: null,
        loadedPage: 0,
        pendingPage: null,
      };
      return query.length > 0 ? startRequest(resetState, 1) : resetState;
    }

    case 'next':
      if (status !== 'ready' || !snap.more) {
        return state;
      }
      return startRequest(state, loadedPage + 1);

    case 'retry':
      if (status !== 'error' || pendingPage === null) {
        return state;
      }
      return startRequest(state, pendingPage);

    case 'move': {
      if (items.length === 0) {
        return state;
      }
      const index = items.findIndex(item => item.id === selected);
      if (index === -1) {
        return state;
      }
      const next = ((index + event.by) % items.length + items.length) % items.length;
      return {
        ...state,
        snap: { ...snap, selected: items[next].id },
      };
    }

    case 'failure': {
      if (activeRequest === null || event.request !== activeRequest) {
        return state;
      }
      return {
        ...state,
        snap: { ...snap, status: 'error' },
        activeRequest: null,
      };
    }

    case 'success': {
      if (activeRequest === null || event.request !== activeRequest) {
        return state;
      }
      const merged = items.map(item => ({ id: item.id, label: item.label }));
      const indexById = new Map(merged.map((item, idx) => [item.id, idx]));
      for (const item of event.items) {
        const existingIdx = indexById.get(item.id);
        if (existingIdx !== undefined) {
          merged[existingIdx] = { id: item.id, label: item.label };
        } else {
          indexById.set(item.id, merged.length);
          merged.push({ id: item.id, label: item.label });
        }
      }
      const nextSelected = selected !== null
        ? selected
        : (merged.length > 0 ? merged[0].id : null);
      return {
        snap: {
          ...snap,
          status: 'ready',
          items: merged,
          selected: nextSelected,
          more: event.more,
        },
        activeRequest: null,
        loadedPage: pendingPage ?? loadedPage + 1,
        pendingPage: null,
      };
    }

    default:
      return state;
  }
}

/** @type {PickerEvent[][]} */
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(events => events.reduce(reduce, initialState()).snap)));
