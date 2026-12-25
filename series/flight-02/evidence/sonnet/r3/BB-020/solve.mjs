import { readFileSync } from 'node:fs';

// Every code point is a node in one permanent list. An edit is "server" (executed),
// "pending" (in the queue) or "off" (undone).
const inDraft = edit => edit.status !== 'off';
const inConfirmed = edit => edit.status === 'server';
const shows = (node, includes) => includes(node.owner) && !node.killers.some(includes);

function nodes(head) {
  const out = [];
  for (let node = head.next; node; node = node.next) out.push(node);
  return out;
}

const textOf = (head, includes) =>
  nodes(head).filter(node => shows(node, includes)).map(node => node.ch).join('');

function insertAfter(predecessor, text, owner) {
  let last = predecessor;
  for (const ch of text) {
    const node = { ch, owner, killers: [], next: last.next };
    last.next = node;
    last = node;
  }
}

/** Target and insert against the view selected by `includes`. */
function perform(head, includes, { at, remove, text }, owner) {
  let pos = 0;
  let predecessor = head;
  for (let node = head.next; node && pos < at + remove; node = node.next) {
    if (!shows(node, includes)) continue;
    if (pos < at) predecessor = node;
    else owner.targets.push(node);
    pos += node.ch.length;
  }
  for (const node of owner.targets) node.killers.push(owner);
  insertAfter(predecessor, text, owner);
}

function diff(all, before) {
  const splices = [];
  let pos = 0;
  let at = 0;
  let remove = 0;
  let text = '';
  const flush = () => {
    if (remove || text) splices.push([at, remove, text]);
    remove = 0;
    text = '';
  };
  all.forEach((node, i) => {
    const was = before[i];
    const is = shows(node, inDraft);
    if (was && is) {
      flush();
      pos += node.ch.length;
      return;
    }
    if (!was && !is) return;
    if (!remove && !text) at = pos;
    if (was) {
      remove += node.ch.length;
      pos += node.ch.length;
    } else {
      text += node.ch;
    }
  });
  flush();
  return splices;
}

function reconcile({ base, events }) {
  const head = { next: null };
  insertAfter(head, base, { status: 'server', targets: [] });
  let rev = 0;
  const buffered = new Map();
  const queue = [];
  let redo = [];

  const execute = event => {
    if (event.type === 'ack') {
      queue.shift().status = 'server';
    } else {
      perform(head, inConfirmed, event, { status: 'server', targets: [] });
    }
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = { id: event.id, status: 'pending', targets: [] };
        perform(head, inDraft, event, edit);
        queue.push(edit);
        redo = [];
        break;
      }
      case 'undo':
        if (queue.length) {
          const edit = queue.pop();
          edit.status = 'off';
          redo.push(edit);
        }
        break;
      case 'redo':
        if (redo.length) {
          const edit = redo.pop();
          edit.status = 'pending';
          queue.push(edit);
        }
        break;
      case 'remote':
      case 'ack':
        if (event.rev <= rev || buffered.has(event.rev)) break;
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          rev += 1;
          execute(buffered.get(rev));
          buffered.delete(rev);
        }
        break;
    }
  }

  const confirmed = textOf(head, inConfirmed);
  const all = nodes(head);
  for (const edit of queue) edit.status = 'off';
  const pending = queue.map(edit => {
    const before = all.map(node => shows(node, inDraft));
    edit.status = 'pending';
    return { id: edit.id, splices: diff(all, before) };
  });
  return { rev, confirmed, text: textOf(head, inDraft), pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
