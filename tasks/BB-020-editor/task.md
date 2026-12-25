# Reconcile an offline draft

After reconnecting, uploads sometimes erase a collaborator's text. Repair `solve.mjs`. Edit only that file. Use Node.js 22 without dependencies. Run `node smoke.mjs` for examples.

`node solve.mjs` reads a JSON array of independent sessions from stdin. Write one JSON array of final results to stdout in input order. Each session has a string `base` and an array `events` in arrival order. Initially the confirmed text and the draft both equal `base`, server revision `rev` is 0 and the pending queue and redo stack are empty.

## Events

| Event | Effect |
| --- | --- |
| `{"type":"local","id":"p","at":1,"remove":2,"text":"!"}` | Replace a range in the current draft. Append this edit to pending and clear redo, even for an empty edit. |
| `{"type":"undo"}` | Move the last pending edit to the top of redo, disabling its effects. |
| `{"type":"redo"}` | Move the top redo edit back to the end of pending, enabling its original effects. |
| `{"type":"remote","rev":2,"at":1,"remove":0,"text":"x"}` | Replace a range in the confirmed text. |
| `{"type":"ack","rev":1,"id":"p"}` | Commit the first pending edit to confirmed and dequeue it. Its ID is guaranteed to match at execution. The draft stays unchanged. |

Ignore undo or redo with an empty source. Remote and ack share a revision stream. Keep only the first arrival per revision. Buffer until the next consecutive revision is available, then execute it and every consecutive buffered successor before the next arrival. Advance `rev` for each executed revision. Leave gaps unresolved at end. Server events never clear redo.

## Concurrent edits

Offsets and lengths count UTF-16 code units from zero. Each Unicode code point has a distinct identity and a permanent place relative to all existing characters, even while invisible.

An edit targets exactly the characters visible in its own view in `[at, at + remove)`. Place the new characters together, in string order, immediately after the character visible just before `at` in that view before editing. At zero place them at the very beginning. This puts them before **all** existing characters following that predecessor, including hidden ones. Later insertions at the same predecessor come first. Undo and redo never retarget or reposition an edit.

Confirmed shows the base with executed server changes. The draft also includes pending insertions. Hide a character if any edit included in that view targets it. Equal text never implies shared identity.

## Result

Return `{rev, confirmed, text, pending}` where `text` is the draft string. Report pending edits in queue order as `{id, splices}`, including edits with no remaining effect.

Starting from final confirmed, enable pending edits one by one. For each edit, keep every character identity visible both before and after it as a separator. In each gap between separators (including both ends), emit one `[at, remove, text]` replacing the entire old gap with the new one. Skip only gaps empty on both sides. Use offsets in the view **before this edit**, sorted ascending, so each edit's splices can be applied right to left.

For example, deleting `bc` in `abcd` locally while a remote inserts `X` between them yields `aXd`. Upload `[[1,1,""],[3,1,""]]` against `abXcd`.

Inputs have the shapes shown. Local IDs are unique strings. Revisions are positive integers up to 1000. Strings contain valid Unicode. Executed ranges are valid integer offsets in their view and never split a surrogate pair. Each session has at most 200 events and 4000 UTF-16 units across base and inserted texts.
