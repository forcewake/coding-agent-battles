import { readFileSync } from 'node:fs';

function run(events) {
  const requests = [];
  let state = {scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests};
  let active = null;
  let page = 0;
  let failedPage = null;
  function start(n) {
    requests.push({scope: state.scope, query: state.query, page: n});
    active = {number: requests.length, page: n};
    state.status = 'loading';
  }
  for (const event of events) {
    switch (event.type) {
      case 'cancel':
        active = null;
        page = 0;
        failedPage = null;
        state = {scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests};
        break;
      case 'search': {
        const query = event.query.trim();
        if (state.scope === event.scope && state.query === query) break;
        active = null;
        page = 0;
        failedPage = null;
        state = {scope: event.scope, query, status: 'idle', items: [], selected: null, more: false, requests};
        if (query) start(1);
        break;
      }
      case 'next':
        if (state.status === 'ready' && state.more) start(page + 1);
        break;
      case 'retry':
        if (state.status === 'error') start(failedPage);
        break;
      case 'move':
        if (state.items.length) {
          const index = state.items.findIndex(item => item.id === state.selected);
          state.selected = state.items[(index + event.by + state.items.length) % state.items.length].id;
        }
        break;
      case 'failure':
      case 'success': {
        if (!active || event.request !== active.number) break;
        const completedPage = active.page;
        active = null;
        if (event.type === 'failure') {
          failedPage = completedPage;
          state.status = 'error';
          break;
        }
        page = completedPage;
        state.status = 'ready';
        state.more = event.more;
        const indices = new Map(state.items.map((item, index) => [item.id, index]));
        for (const item of event.items) {
          if (indices.has(item.id)) state.items[indices.get(item.id)] = {id: item.id, label: item.label};
          else {
            indices.set(item.id, state.items.length);
            state.items.push({id: item.id, label: item.label});
          }
        }
        if (state.selected === null && state.items.length) state.selected = state.items[0].id;
        break;
      }
    }
  }
  return state;
}
const lists = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(lists.map(run)));
