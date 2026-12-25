# Rebase an offline outbox

A notes app edits records offline and syncs later. Its engine keeps rejected edits, trusts replies from dead connections and lets old pushes resurrect deleted records. Repair `solve.mjs`. Edit only `solve.mjs`. Use Node.js 22 with no dependencies. Run `node smoke.mjs` for two examples.

`node solve.mjs` reads one JSON array of independent event lists from stdin and writes exactly one JSON array of final snapshots to stdout, in input order. Each list starts empty and offline.

## Model

**Base** is the last known server state. It maps ids to entries. An entry has a version and is either live with `parent` and `fields`, or a tombstone. An id without an entry is not live and has version 0. **Pending** is the ordered queue of local ops, each sent or unsent. The **view** is base with every pending op applied in queue order. Local edits never change versions.

A record is **visible** when it is live and its `parent` is `null` or visible. Members of a parent cycle are not visible.

| Kind | Valid when | Effect |
| --- | --- | --- |
| `create` | `id` is not live, and `parent` is `null` or visible | `id` becomes live with this `parent` and `fields` |
| `patch` | `id` is visible | Set each key of `fields`. A `null` value removes the key. |
| `delete` | `id` is visible | `id` becomes a tombstone |

**Rebase** rebuilds the view from base. Replay pending in order. An op that is invalid at its turn leaves pending permanently and its op id is appended to `dropped`. Surviving ops retain their sent flags.

## Events

| Event | Behavior |
| --- | --- |
| `{"type":"local","op":"o1","kind":"create","id":"a","parent":null,"fields":{"t":"x"}}` | `patch` omits `parent`. `delete` omits `parent` and `fields`. If the op is valid in the view, append it to pending as unsent. Otherwise ignore it. |
| `{"type":"connect","epoch":2}` | Ignore unless `epoch` exceeds every earlier accepted epoch. Go online in this epoch and mark all pending unsent. |
| `{"type":"disconnect"}` | Go offline and mark all pending unsent. |
| `{"type":"flush","max":2}` | Online only. While fewer than `max` pending ops are sent, mark the oldest unsent op sent. If any were marked, append `{epoch, ops}` to `sent`, with their op ids in that order. |
| `{"type":"remote","id":"a","version":4,"parent":null,"fields":{}}` or `{"type":"remote","id":"a","version":5,"deleted":true}` | Server push, in every connection state. Ignore unless `version` exceeds the base version of `id`. Replace the base entry with this record or tombstone at this version, then rebase. |
| `{"type":"ack","epoch":2,"op":"o1","version":7}` | Reply. Remove the op from pending. If `version` exceeds the base version of the op's `id`, apply the op to base and set that version. Otherwise leave base unchanged, because it already holds newer server state. Then rebase. |
| `{"type":"reject","epoch":2,"op":"o1"}` | Reply. Remove the op from pending and append its op id to `dropped`, then rebase. |

Accept a reply only when its `epoch` is the current epoch and its `op` is the first pending op and is sent. Ignore every other reply.

## Snapshot

```json
{"records":[{"id":"a","parent":null,"fields":{"t":"x"},"version":7}],
 "tombstones":[{"id":"b","version":3}],
 "pending":[{"op":"o4","sent":false}],
 "dropped":["o2"],
 "sent":[{"epoch":2,"ops":["o1","o2"]}]}
```

`records` holds the visible records of the view and `tombstones` the tombstones of base, each sorted by `id` in UTF-16 code unit order. Every `version` is the base version of that id. `pending` is in queue order, `dropped` in drop order and `sent` in flush order.

## Limits

Inputs have the shapes shown. Op ids are unique within a list. Ids and field keys are non-empty strings. Field values are strings, integers or booleans, plus `null` in patches. Versions, epochs and `max` are positive integers below 2^31. A list has at most 500 events and a run at most 5,000 in total. A run must finish within 15 seconds.
