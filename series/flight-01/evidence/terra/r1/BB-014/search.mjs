import { readFileSync } from 'node:fs';

function run(events) {
  let state = {scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests: []};
  let active = null, page = 0, failedPage = null;
  function reset() {
    state = {scope: 'docs', query: '', status: 'idle', items: [], selected: null, more: false, requests: state.requests};
    active = null; page = 0; failedPage = null;
  }
  function start(n) {
    state.requests.push({scope: state.scope, query: state.query, page: n});
    active = state.requests.length;
    state.status = 'loading';
  }
  for (const event of events) {
    switch (event.type) {
      case 'cancel': reset(); break;
      case 'search': {
        const query = event.query.trim();
        if (state.scope === event.scope && state.query === query) break;
        reset(); state.scope = event.scope; state.query = query;
        if (query) start(1);
        break;
      }
      case 'next':
        if (state.status === 'ready' && state.more) start(page + 1);
        break;
      case 'retry':
        if (state.status === 'error') start(failedPage);
        break;
      case 'move': {
        if (!state.items.length) break;
        const i = state.items.findIndex(item => item.id === state.selected);
        state.selected = state.items[(i + event.by + state.items.length) % state.items.length].id;
        break;
      }
      case 'failure':
      case 'success': {
        if (active === null || event.request !== active) break;
        const requestPage = state.requests[active - 1].page;
        active = null;
        if (event.type === 'failure') {
          state.status = 'error'; failedPage = requestPage; break;
        }
        page = requestPage; state.status = 'ready'; state.more = event.more;
        const positions = new Map(state.items.map((item, i) => [item.id, i]));
        for (const item of event.items) {
          if (positions.has(item.id)) state.items[positions.get(item.id)] = {...item};
          else { positions.set(item.id, state.items.length); state.items.push({...item}); }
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
