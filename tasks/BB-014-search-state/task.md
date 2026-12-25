# Keep typeahead suggestions current

The same picker searches documents and people. Users see old suggestions after typing quickly, and loading another page can move their keyboard selection. Repair the reducer in `search.mjs`. Edit only `search.mjs`. Use Node.js 20+ with no dependencies. Run `node smoke.mjs` for two examples.

`node search.mjs` reads one JSON array of independent event lists from stdin. Write exactly one JSON array of final snapshots to stdout, in input order. Each list starts with this snapshot.

```json
{"scope":"docs","query":"","status":"idle","items":[],"selected":null,"more":false,"requests":[]}
```

Starting a request sets `status` to `"loading"` and appends `{scope, query, page}` to `requests`. Its request number is its **one-based position** in that history. Keep history for the entire list, including canceled and failed requests. The picker has at most one active request. Only its first completion counts. Ignore all other completions even if the scope, query and page match again.

| Event | Behavior |
| --- | --- |
| `{"type":"search","scope":"people","query":" an "}` | Trim the query with JS `trim()`. Ignore an unchanged scope and trimmed query in every status. On either change, discard the active request, reset the snapshot except history and set the new scope and query. Start page 1 unless the query is empty. |
| `{"type":"next"}` | Only when ready with `more` true, start the next page. |
| `{"type":"success","request":1,"items":[{"id":"a","label":"Ann"}],"more":true}` | Set status to `"ready"` and take `more` from the event, even on an empty page. Append new IDs in arrival order. Repeated IDs update the label in place, last label wins. Keep the selected ID. If none is selected, select the first item if present. |
| `{"type":"failure","request":1}` | Set status to `"error"`. |
| `{"type":"retry"}` | Only in error, start the failed page again with a fresh request number. |
| `{"type":"move","by":-1}` | Move the selection by one item forward (+1) or backward (−1), wrapping at both ends. Works in every status with items. |
| `{"type":"cancel"}` | Discard the active request and return to the initial snapshot except history, in every status. |

Loading another page, failing and retrying preserve items, selection and `more`. Ignore inapplicable events. Inputs have the shapes shown. Scopes are `"docs"` or `"people"`. IDs and labels are strings. Compare strings exactly after the specified query trimming.
