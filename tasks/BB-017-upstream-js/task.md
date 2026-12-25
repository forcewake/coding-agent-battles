# Give every heading its own anchor

A documentation builder turns headings into link anchors. Some pages end up with two headings sharing one anchor, so links jump to the wrong section. Repair `solve.mjs`. Edit only `solve.mjs`. Use Node.js 20+ with no dependencies. Run `node smoke.mjs` for two examples.

`node solve.mjs` reads one JSON array of independent event lists from stdin. Write exactly one JSON array to stdout, in input order. Each result is the array of anchors for that list's headings, in order.

| Event | Behavior |
| --- | --- |
| `{"type":"heading","text":"Set up","preserveCase":false}` | Emit one anchor. |
| `{"type":"reset"}` | Start a new page. Forget every earlier heading and anchor. Emit nothing. |

Build an anchor in two steps.

1. **Slug.** Replace each run of characters other than ASCII letters and digits with one `-`, then drop a leading or trailing `-`. Lowercase the result unless `preserveCase` is true. `"Set up!"` becomes `set-up`.
2. **Uniqueness.** Use the slug itself if no earlier heading on the page received that anchor. Otherwise append `-N`, where N is the lowest integer from 2 upward that gives an unused anchor.

Anchors that differ only in letter case count as the same anchor. Emit the slug's own case. An empty slug always emits `""` and is never numbered.

Never change an anchor already emitted. Keep digits in the heading text as written, so `v-2` and `v-02` are different anchors. Inputs have the shapes shown.
