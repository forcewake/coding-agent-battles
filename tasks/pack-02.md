# Pack 02 · Two upstream regressions

Both exercises adapt defects fixed in public libraries. You work on a small standalone program. Its inputs, outputs and scope are specified in the brief. Grading needs no upstream checkout, package install, network, account or model.

[Manifest](../docs/pack/pack-02.json) · [Grader](../scripts/battle.py) · [Isolation](../docs/isolation.md) · [Pack 01](pack-01.md)

## What the controls catch

| Exercise | Starter | Partial fix | Reference | Critical checks |
|---|---:|---:|---:|---:|
| [BB-017 · Unique heading anchors](BB-017-upstream-js/task.md) | 7/16 | 9/16 | 16/16 | 9 |
| [BB-018 · Slicing numeric ranges](BB-018-upstream-py/task.md) | 8/16 | 13/16 | 16/16 | 10 |

These counts describe the bundled code. Both partial fixes pass smoke. Both fail the full verifier.

**BB-017 · Node.js.** A repeated heading can generate an anchor that a literal heading already claimed. The partial fix remembers generated names but still assigns a taken suffix. The [slugify provenance](BB-017-upstream-js/PROVENANCE.md) identifies the two upstream revisions and explains the narrower character set and numbering rules. [Compare the controls](../docs/pack/index.html#BB-017).

**BB-018 · Python.** A reverse slice of a descending range can come back empty. The partial fix handles omitted bounds but clips explicit out-of-range indices as if traversing forwards. The [more-itertools provenance](BB-018-upstream-py/PROVENANCE.md) includes the original regression, implementation digests and a replay against both upstream versions. [Compare the controls](../docs/pack/index.html#BB-018).

The [regression suite](../tests/test_controls.py) checks four additional smoke-passing errors. Two drop page resets or case folding. Two confuse an explicit stop of −1 with an omitted bound or apply only the first slice. Each must fail a named critical check.

## Run locally

Use Python 3.11+ with SQLite 3.25+ and Node.js 20+. Run from the repository root on a [supported host](../docs/isolation.md). The self-test covers both packs. It reruns the controls and checks them against the committed manifests.

```sh
python3 scripts/battle.py --isolate self-test
python3 -m unittest discover -s tests -p test_controls.py
python3 scripts/battle.py prepare BB-017 ../try-BB-017
```

Give the agent only the new workspace. Follow the [shared instructions](pack-01.md#2-give-an-agent-a-workspace), then review the solution before executing it. Use a disposable machine for untrusted code. The flag protects grading only. It cannot restrict the agent while it writes a solution.

```sh
python3 scripts/battle.py --isolate grade BB-017 ../try-BB-017 > ../try-BB-017.json
python3 scripts/battle.py --isolate replay BB-017 ../try-BB-017 ../try-BB-017.json
```

Use BB-018 in place of BB-017 throughout for the Python exercise. Keep the receipt outside the workspace. A scored failure exits 1 and still produces a receipt. A successful replay confirms that the verdict reproduced, including a failure. See the [exit codes](pack-01.md#3-grade-and-reproduce).

## Reading results

The cases and fixes are public. Prior exposure is possible. Passing either exercise gives evidence about the specified adapter only. The optional source audits in the provenance files fetch upstream code and require separate review. Upstream licence details are recorded with each adaptation.

[Flight 01](../series/flight-01/plan.md) treats these two exercises as exploratory and keeps them separate from its four-task primary comparison. Use the same frozen revision for replay. To submit your own series, start with the [contributor guide](../community/README.md).
