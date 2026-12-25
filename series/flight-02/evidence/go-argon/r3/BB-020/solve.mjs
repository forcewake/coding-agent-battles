import { readFileSync } from 'node:fs';

/**
 * @typedef {{cp: string, len: number, origin: Edit | null, targetedBy: Edit[]}} CharNode
 * @typedef {{id: string | null}} Edit
 */

/**
 * @param {CharNode} node
 * @param {Set<Edit>} activeEdits
 */
function isVisible(node, activeEdits) {
  if (node.origin !== null && !activeEdits.has(node.origin)) return false;
  const killers = node.targetedBy;
  for (let i = 0; i < killers.length; i++) {
    if (activeEdits.has(killers[i])) return false;
  }
  return true;
}

/**
 * @param {CharNode[]} doc
 * @param {Set<Edit>} activeEdits
 */
function renderView(doc, activeEdits) {
  let out = '';
  for (let i = 0; i < doc.length; i++) {
    const node = doc[i];
    if (isVisible(node, activeEdits)) out += node.cp;
  }
  return out;
}

/**
 * Execute a newly applied edit (local at arrival, or remote at rev execution)
 * against the view defined by `viewEdits`, mutating `doc` and registering targets.
 *
 * @param {CharNode[]} doc
 * @param {Set<Edit>} viewEdits
 * @param {Edit} editObj
 * @param {number} at
 * @param {number} remove
 * @param {string} text
 */
function executeEdit(doc, viewEdits, editObj, at, remove, text) {
  const endRemove = at + remove;
  /** @type {CharNode | null} */
  let predNode = null;
  let predDocIdx = -1;
  let pos = 0;

  for (let i = 0; i < doc.length; i++) {
    const node = doc[i];
    if (!isVisible(node, viewEdits)) continue;
    const nextPos = pos + node.len;
    if (nextPos === at) {
      predNode = node;
      predDocIdx = i;
    }
    if (remove > 0 && pos >= at && nextPos <= endRemove) {
      node.targetedBy.push(editObj);
    }
    pos = nextPos;
    if (pos >= endRemove && (at === 0 || predNode !== null)) {
      break;
    }
  }

  if (text.length > 0) {
    /** @type {CharNode[]} */
    const newNodes = [];
    for (const cp of text) {
      newNodes.push({ cp, len: cp.length, origin: editObj, targetedBy: [] });
    }
    const insertIdx = at === 0 ? 0 : predDocIdx + 1;
    doc.splice(insertIdx, 0, ...newNodes);
  }
}

function reconcile({ base, events }) {
  /** @type {CharNode[]} */
  const doc = [];
  for (const cp of base) {
    doc.push({ cp, len: cp.length, origin: null, targetedBy: [] });
  }

  /** @type {Set<Edit>} */
  const confirmedEdits = new Set();
  /** @type {Edit[]} */
  const pendingQueue = [];
  /** @type {Edit[]} */
  const redoStack = [];
  /** @type {Set<Edit>} */
  const draftEdits = new Set();

  let rev = 0;
  /** @type {Set<number>} */
  const seenRevs = new Set();
  /** @type {Map<number, any>} */
  const buffer = new Map();

  function runServerEvent(ev) {
    if (ev.type === 'ack') {
      const committed = /** @type {Edit} */ (pendingQueue.shift());
      confirmedEdits.add(committed);
      // draftEdits already contains `committed` (confirmedEdits U pendingQueue), so draft is unchanged
    } else if (ev.type === 'remote') {
      /** @type {Edit} */
      const remoteEdit = { id: null };
      executeEdit(doc, confirmedEdits, remoteEdit, ev.at, ev.remove, ev.text);
      confirmedEdits.add(remoteEdit);
      draftEdits.add(remoteEdit);
    }
  }

  for (const event of events) {
    switch (event.type) {
      case 'local': {
        /** @type {Edit} */
        const localEdit = { id: event.id };
        executeEdit(doc, draftEdits, localEdit, event.at, event.remove, event.text);
        pendingQueue.push(localEdit);
        draftEdits.add(localEdit);
        redoStack.length = 0;
        break;
      }
      case 'undo': {
        if (pendingQueue.length > 0) {
          const undone = /** @type {Edit} */ (pendingQueue.pop());
          draftEdits.delete(undone);
          redoStack.push(undone);
        }
        break;
      }
      case 'redo': {
        if (redoStack.length > 0) {
          const redone = /** @type {Edit} */ (redoStack.pop());
          pendingQueue.push(redone);
          draftEdits.add(redone);
        }
        break;
      }
      case 'ack':
      case 'remote': {
        if (event.rev <= rev || seenRevs.has(event.rev)) break;
        seenRevs.add(event.rev);
        buffer.set(event.rev, event);
        while (buffer.has(rev + 1)) {
          rev += 1;
          const nextEv = buffer.get(rev);
          buffer.delete(rev);
          runServerEvent(nextEv);
        }
        break;
      }
    }
  }

  const confirmed = renderView(doc, confirmedEdits);
  const text = renderView(doc, draftEdits);

  const stepEdits = new Set(confirmedEdits);
  const pending = [];

  for (const editObj of pendingQueue) {
    const nextStepEdits = new Set(stepEdits);
    nextStepEdits.add(editObj);

    /** @type {[number, number, string][]} */
    const splices = [];
    let beforeOffset = 0;
    let gapStart = 0;
    let gapRemove = 0;
    let gapText = '';

    for (let i = 0; i < doc.length; i++) {
      const node = doc[i];
      const visBefore = isVisible(node, stepEdits);
      const visAfter = isVisible(node, nextStepEdits);

      if (!visBefore && !visAfter) {
        continue;
      }
      if (visBefore && visAfter) {
        if (gapRemove > 0 || gapText.length > 0) {
          splices.push([gapStart, gapRemove, gapText]);
        }
        beforeOffset += node.len;
        gapStart = beforeOffset;
        gapRemove = 0;
        gapText = '';
      } else if (visBefore) {
        gapRemove += node.len;
        beforeOffset += node.len;
      } else {
        gapText += node.cp;
      }
    }

    if (gapRemove > 0 || gapText.length > 0) {
      splices.push([gapStart, gapRemove, gapText]);
    }

    pending.push({ id: /** @type {string} */ (editObj.id), splices });
    stepEdits.add(editObj);
  }

  return { rev, confirmed, text, pending };
}

const sessions = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(sessions.map(reconcile)));
