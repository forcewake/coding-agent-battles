import { readFileSync } from 'node:fs';

/**
 * Every Unicode code point is an atom with a permanent place in one global
 * sequence. Views (confirmed, draft) are subsequences: an atom is visible in
 * a view when its owner edit belongs to the view and no view edit targets it.
 * Offsets and lengths count UTF-16 code units and never split a surrogate.
 */

const points = (text) => Array.from(text ?? '');

function reconcile({ base, events }) {
  const atoms = points(base).map((ch) => ({ ch, owner: null, targeters: [] }));
  const executed = new Set(); // remote and acknowledged edits
  const pending = [];        // queue of local edits
  const redo = [];            // stack of undone edits
  let rev = 0;
  const seen = new Set();     // first arrival per revision wins
  const buffered = new Map(); // revisions waiting for their predecessor

  const visibleIn = (atom, view) =>
    (atom.owner === null || view.has(atom.owner)) &&
    atom.targeters.every((t) => !view.has(t));

  const viewList = (view) => atoms.filter((atom) => visibleIn(atom, view));

  const draftView = () => new Set([...executed, ...pending]);

  const applyEdit = (id, viewAtoms, at, remove, text) => {
    let start = 0;
    let units = 0;
    while (start < viewAtoms.length && units < at) {
      units += viewAtoms[start].ch.length;
      start += 1;
    }
    const targets = [];
    let walked = 0;
    while (walked < remove) {
      const atom = viewAtoms[start + targets.length];
      targets.push(atom);
      walked += atom.ch.length;
    }
    const edit = { id, targets: new Set(targets), atoms: [] };
    for (const ch of points(text)) {
      edit.atoms.push({ ch, owner: edit, targeters: [] });
    }
    const predecessor = at > 0 ? viewAtoms[start - 1] : null;
    const index = predecessor === null ? 0 : atoms.indexOf(predecessor) + 1;
    atoms.splice(index, 0, ...edit.atoms);
    for (const target of targets) target.targeters.push(edit);
    return edit;
  };

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const edit = applyEdit(event.id, viewList(draftView()),
          event.at, event.remove, event.text);
        pending.push(edit);
        redo.length = 0;
        break;
      }
      case 'undo':
        if (pending.length) redo.push(pending.pop());
        break;
      case 'redo':
        if (redo.length) pending.push(redo.pop());
        break;
      case 'remote':
      case 'ack': {
        if (seen.has(event.rev)) break;
        seen.add(event.rev);
        buffered.set(event.rev, event);
        while (buffered.has(rev + 1)) {
          const arrival = buffered.get(rev + 1);
          buffered.delete(rev + 1);
          rev += 1;
          if (arrival.type === 'remote') {
            executed.add(applyEdit(null, viewList(executed),
              arrival.at, arrival.remove, arrival.text));
          } else if (pending.length && pending[0].id === arrival.id) {
            executed.add(pending.shift());
          }
        }
        break;
      }
    }
  }

  const render = (list) => list.map((atom) => atom.ch).join('');
  const confirmed = render(viewList(executed));
  const text = render(viewList(draftView()));

  // Upload splices: enable pending edits one by one over final confirmed.
  const pendingOut = [];
  let enabled = new Set(executed);
  for (const edit of pending) {
    const beforeSet = new Set(viewList(enabled));
    const after = new Set(enabled);
    after.add(edit);
    const splices = [];
    let pos = 0;      // offset in the view before this edit
    let gapStart = 0;
    let oldUnits = 0;
    let newText = '';
    const flush = () => {
      if (oldUnits > 0 || newText.length > 0) {
        splices.push([gapStart, oldUnits, newText]);
      }
      oldUnits = 0;
      newText = '';
    };
    for (const atom of atoms) {
      const visBefore = beforeSet.has(atom);
      const visAfter = visibleIn(atom, after);
      if (visBefore && visAfter) {
        flush();
        pos += atom.ch.length;
        gapStart = pos;
      } else if (visBefore) {
        oldUnits += atom.ch.length;
        pos += atom.ch.length;
      } else if (visAfter) {
        newText += atom.ch;
      }
    }
    flush();
    pendingOut.push({ id: edit.id, splices });
    enabled = after;
  }

  return { rev, confirmed, text, pending: pendingOut };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
