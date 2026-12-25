import { readFileSync } from 'node:fs';

function reconcile({ base, events }) {
  /** @type {{ch:string,len:number,confirmedExists:boolean,pendingExists:boolean,hidConf:number,hidPend:number}[]} */
  const chars = [];
  for (const ch of Array.from(base)) {
    chars.push({
      ch,
      len: ch.length,
      confirmedExists: true,
      pendingExists: false,
      hidConf: 0,
      hidPend: 0,
    });
  }

  let pending = [];
  let redo = [];
  let rev = 0;
  const buffered = new Map();

  function addPendingEdit(edit) {
    for (const c of edit.inserted) c.pendingExists = true;
    for (const t of edit.targets) t.hidPend += 1;
  }

  function removePendingEdit(edit) {
    for (const c of edit.inserted) c.pendingExists = false;
    for (const t of edit.targets) t.hidPend -= 1;
  }

  function addConfirmedEdit(edit) {
    for (const c of edit.inserted) c.confirmedExists = true;
    for (const t of edit.targets) t.hidConf += 1;
  }

  function visibleList(mode) {
    const out = [];
    if (mode === 'confirmed') {
      for (const c of chars) {
        if (c.confirmedExists && c.hidConf === 0) out.push(c);
      }
    } else {
      for (const c of chars) {
        if ((c.confirmedExists || c.pendingExists) &&
            (c.hidConf + c.hidPend) === 0) {
          out.push(c);
        }
      }
    }
    return out;
  }

  function locate(view, at, remove) {
    let offset = 0;
    let predecessor = null;
    const targets = [];
    const rangeEnd = at + remove;
    for (const c of view) {
      const start = offset;
      const end = offset + c.len;
      if (end <= at) {
        predecessor = c;
      } else if (start < rangeEnd && end > at) {
        targets.push(c);
      }
      offset = end;
    }
    return { predecessor, targets };
  }

  function makeEdit(view, text, at, remove, id) {
    const { predecessor, targets } = locate(view, at, remove);
    const inserted = [];
    for (const ch of Array.from(text)) {
      inserted.push({
        ch,
        len: ch.length,
        confirmedExists: false,
        pendingExists: false,
        hidConf: 0,
        hidPend: 0,
      });
    }
    let insertAt = 0;
    if (predecessor !== null) {
      insertAt = chars.indexOf(predecessor) + 1;
    }
    if (inserted.length) chars.splice(insertAt, 0, ...inserted);
    return { id, inserted, targets };
  }

  function spliceFor(beforeSeq, afterSeq) {
    const beforeSet = new Set(beforeSeq);
    const afterSet = new Set(afterSeq);
    const newGaps = [[]];
    for (const c of afterSeq) {
      if (beforeSet.has(c)) {
        newGaps.push([]);
      } else {
        newGaps[newGaps.length - 1].push(c.ch);
      }
    }
    const splices = [];
    let gapIndex = 0;
    let offset = 0;
    let gapStart = 0;
    let oldLen = 0;
    for (const c of beforeSeq) {
      if (afterSet.has(c)) {
        const newText = newGaps[gapIndex].join('');
        if (oldLen !== 0 || newText !== '') {
          splices.push([gapStart, oldLen, newText]);
        }
        offset += c.len;
        gapStart = offset;
        oldLen = 0;
        gapIndex += 1;
      } else {
        oldLen += c.len;
        offset += c.len;
      }
    }
    const finalText = newGaps[gapIndex].join('');
    if (oldLen !== 0 || finalText !== '') {
      splices.push([gapStart, oldLen, finalText]);
    }
    return splices;
  }

  function executeServerEvent(event) {
    if (event.type === 'remote') {
      const view = visibleList('confirmed');
      const edit = makeEdit(view, event.text, event.at, event.remove, null);
      addConfirmedEdit(edit);
    } else {
      // ack
      if (pending.length === 0) return;
      const edit = pending.shift();
      removePendingEdit(edit);
      addConfirmedEdit(edit);
    }
  }

  function receiveRevision(event) {
    if (event.rev <= rev) return;
    if (buffered.has(event.rev)) return;
    buffered.set(event.rev, event);
    while (buffered.has(rev + 1)) {
      const next = buffered.get(rev + 1);
      buffered.delete(rev + 1);
      rev += 1;
      executeServerEvent(next);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const view = visibleList('draft');
        const edit = makeEdit(view, event.text, event.at, event.remove, event.id);
        addPendingEdit(edit);
        pending.push(edit);
        redo = [];
        break;
      }
      case 'undo': {
        if (pending.length) {
          const edit = pending.pop();
          removePendingEdit(edit);
          redo.push(edit);
        }
        break;
      }
      case 'redo': {
        if (redo.length) {
          const edit = redo.pop();
          addPendingEdit(edit);
          pending.push(edit);
        }
        break;
      }
      case 'remote':
      case 'ack': {
        receiveRevision(event);
        break;
      }
    }
  }

  const confirmedText = visibleList('confirmed').map(c => c.ch).join('');
  const draftText = visibleList('draft').map(c => c.ch).join('');

  // Reconstruct each pending edit's splices against the view built so far.
  for (const edit of pending) removePendingEdit(edit);
  const pendingOutput = [];
  for (const edit of pending) {
    const beforeSeq = visibleList('draft');
    addPendingEdit(edit);
    const afterSeq = visibleList('draft');
    pendingOutput.push({
      id: edit.id,
      splices: spliceFor(beforeSeq, afterSeq),
    });
  }

  return {
    rev,
    confirmed: confirmedText,
    text: draftText,
    pending: pendingOutput,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
