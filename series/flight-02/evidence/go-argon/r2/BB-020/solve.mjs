import { readFileSync } from 'node:fs';

function executeEdit(doc, activeEdits, editObj, at, remove, text, nextUid) {
  const hiddenUids = new Set();
  for (const ed of activeEdits) {
    for (const uid of ed.targets) {
      hiddenUids.add(uid);
    }
  }

  const targets = new Set();
  let insertIdx = at === 0 ? 0 : -1;
  let pos = 0;
  const endRemove = at + remove;

  for (let i = 0; i < doc.length; i++) {
    const node = doc[i];
    const created = node.origin === null || activeEdits.has(node.origin);
    if (!created || hiddenUids.has(node.uid)) continue;

    const nextPos = pos + node.len;
    if (nextPos === at) {
      insertIdx = i + 1;
    }
    if (remove > 0 && pos >= at && nextPos <= endRemove) {
      targets.add(node.uid);
    }
    pos = nextPos;
  }

  editObj.targets = targets;

  if (text.length > 0) {
    const newNodes = [];
    for (const ch of text) {
      newNodes.push({
        uid: nextUid.val++,
        ch,
        len: ch.length,
        origin: editObj,
      });
    }
    doc.splice(insertIdx, 0, ...newNodes);
  }
}

function getVisibility(doc, activeEdits) {
  const hiddenUids = new Set();
  for (const ed of activeEdits) {
    for (const uid of ed.targets) {
      hiddenUids.add(uid);
    }
  }
  const vis = new Array(doc.length);
  for (let i = 0; i < doc.length; i++) {
    const node = doc[i];
    vis[i] =
      (node.origin === null || activeEdits.has(node.origin)) &&
      !hiddenUids.has(node.uid);
  }
  return vis;
}

function renderText(doc, activeEdits) {
  const vis = getVisibility(doc, activeEdits);
  let out = '';
  for (let i = 0; i < doc.length; i++) {
    if (vis[i]) out += doc[i].ch;
  }
  return out;
}

function reconcile({ base, events }) {
  const nextUid = { val: 0 };
  const doc = [];
  for (const ch of base) {
    doc.push({
      uid: nextUid.val++,
      ch,
      len: ch.length,
      origin: null,
    });
  }

  let rev = 0;
  const seenRevs = new Set();
  const revBuffer = new Map();

  const confirmedEdits = new Set();
  const pendingQueue = [];
  const redoStack = [];

  function drainRevisions() {
    while (revBuffer.has(rev + 1)) {
      const nextRev = rev + 1;
      const srvEvent = revBuffer.get(nextRev);
      revBuffer.delete(nextRev);
      rev = nextRev;

      if (srvEvent.type === 'ack') {
        const committed = pendingQueue.shift();
        confirmedEdits.add(committed);
      } else if (srvEvent.type === 'remote') {
        const remEdit = { id: null, targets: null };
        executeEdit(
          doc,
          confirmedEdits,
          remEdit,
          srvEvent.at,
          srvEvent.remove,
          srvEvent.text,
          nextUid
        );
        confirmedEdits.add(remEdit);
      }
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        const draftEdits = new Set(confirmedEdits);
        for (const p of pendingQueue) draftEdits.add(p);

        const locEdit = { id: event.id, targets: null };
        executeEdit(
          doc,
          draftEdits,
          locEdit,
          event.at,
          event.remove,
          event.text,
          nextUid
        );
        pendingQueue.push(locEdit);
        redoStack.length = 0;
        break;
      }

      case 'undo': {
        if (pendingQueue.length > 0) {
          redoStack.push(pendingQueue.pop());
        }
        break;
      }

      case 'redo': {
        if (redoStack.length > 0) {
          pendingQueue.push(redoStack.pop());
        }
        break;
      }

      case 'remote':
      case 'ack': {
        if (!seenRevs.has(event.rev)) {
          seenRevs.add(event.rev);
          if (event.rev > rev) {
            revBuffer.set(event.rev, event);
            drainRevisions();
          }
        }
        break;
      }
    }
  }

  const confirmed = renderText(doc, confirmedEdits);

  const stepEdits = new Set(confirmedEdits);
  const pendingOut = [];
  const n = doc.length;

  for (const pEdit of pendingQueue) {
    const visBefore = getVisibility(doc, stepEdits);
    stepEdits.add(pEdit);
    const visAfter = getVisibility(doc, stepEdits);

    const splices = [];
    let beforeOffset = 0;
    let idx = 0;

    while (idx < n) {
      if (visBefore[idx] && visAfter[idx]) {
        beforeOffset += doc[idx].len;
        idx++;
        continue;
      }
      const gapAt = beforeOffset;
      let remLen = 0;
      let insText = '';
      while (idx < n && !(visBefore[idx] && visAfter[idx])) {
        if (visBefore[idx]) {
          remLen += doc[idx].len;
        }
        if (visAfter[idx]) {
          insText += doc[idx].ch;
        }
        idx++;
      }
      if (remLen > 0 || insText.length > 0) {
        splices.push([gapAt, remLen, insText]);
      }
      beforeOffset += remLen;
    }

    pendingOut.push({ id: pEdit.id, splices });
  }

  const text = renderText(doc, stepEdits);

  return {
    rev,
    confirmed,
    text,
    pending: pendingOut,
  };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
