# Pack 01 · Run a public exercise

Four original, synthetic maintenance tasks. Each starts from a small working project with a defect. The test-design task starts from an inadequate test suite. A first run needs no API token, model, browser or package download.

**[Explore the checks](https://forcewake.github.io/coding-agent-battles/pack/)** · [Manifest](../docs/pack/pack-01.json) · [Grading code](../scripts/battle.py) · [Report policy](../METHODOLOGY.md)

## 1. Calibrate the verifier

From a clean checkout use Python 3.11+ with SQLite 3.25+ and Node.js 20+. On macOS or Linux run the following from the repository root.

```sh
python3 scripts/battle.py list
python3 scripts/battle.py self-test
```

The self-test runs each starter, partial fix and reference, in both case orders. It checks that changing the smoke test invalidates an otherwise correct answer. Any change to frozen inputs or recorded outcomes stops verification.

| Exercise | Starter | Partial fix | Reference | What gets past smoke |
|---|---:|---:|---:|---|
| [BB-013 · Inventory replay](BB-013-stock-ledger/task.md) | 5/15 | 13/15 | 15/15 | Sorting before deduplication lets a backdated retry replace the first event. |
| [BB-014 · Search under latency](BB-014-search-state/task.md) | 6/18 | 15/18 | 18/18 | A stale result looks current after switching away and back to the same query. |
| [BB-015 · Service downtime](BB-015-incident-time/task.md) | 2/14 | 12/14 | 14/14 | Tracking only the previous end loses an outer interval when a shorter interval is nested in it. |
| [BB-016 · Booking test suite](BB-016-test-design/task.md) | 0/16 | 9/16 | 16/16 | A test checks what a calendar operation returns, then misses the corrupted state it leaves behind. |

These are authored controls. The [regression suite](../tests/test_controls.py) also checks two other faulty submissions per exercise. All eight pass smoke and fail a specific critical check. Every partial fix passes its visible smoke test but fails critical checks. For BB-016, three correct implementations must accept the tests before any of the thirteen broken implementations can earn detection credit. Its starter violates the calendar contract, so mutation credit is withheld.

## 2. Give an agent a workspace

```sh
python3 scripts/battle.py prepare BB-013 ../try-BB-013
```

The destination must be new, outside this repository, with an existing parent directory. Only the brief, starter and public smoke files are copied. Give the agent access to the prepared folder alone. Use the same instruction for each participant.

> Read task.md, solve the task in this folder and run the smoke test. Change only the permitted file.

Give each attempt a fresh directory. Record the commit, agent settings, constraints, full wall time, failures and any intervention separately. A public benchmark series needs a committed [series plan](../templates/series.md) **before** the first attempt. A practice receipt by itself does not qualify as a benchmark report.

## 3. Grade and reproduce

Review the solution before executing it. Run untrusted agents and submissions in a disposable environment without network credentials or access to sensitive files. The helper uses fresh directories and a reduced environment. It does **not** prevent filesystem or network access.

```sh
python3 scripts/battle.py grade BB-013 ../try-BB-013 > ../try-BB-013.json
python3 scripts/battle.py replay BB-013 ../try-BB-013 ../try-BB-013.json
```

- **Grade** returns 0 if all checks pass and 1 for a scored failure. Both emit JSON. If the shell stops on nonzero status, inspect the receipt before continuing.
- **Replay** regrades the same files and checks every field, including the task and solution digests. Exit 0 means the receipt matches. A reproduced failure remains a failure.
- **Exit 2** means no valid result or an unmatched replay. Keep the error and the attempt. A candidate crash, timeout or malformed response is a failure of the candidate. A missing runtime or modified grader needs investigation. Do not silently drop either or substitute a new run.

The grader accepts one editable file, checks protected files and rejects extra files. Git metadata and Python caches are ignored and never copied. The external process uses a trusted copy of the starter plus the submitted file. Each group must produce its expected JSON in both orders. Booleans differ from numbers. Verdicts are all-or-nothing. The critical subset highlights consequential regressions. Time limits are 15 seconds per batch, or 65 seconds for the test-design judge with its own timeouts.

Open [the viewer](../docs/pack/index.html) locally and choose the same exercise to compare two JSON receipts. It validates the task digest and the check totals in the browser without uploading the files. A syntactically valid receipt can still be fabricated. Retain the source and rerun the verifier to check it.

## Provenance and limits

Pack 01 was created for this repository in December 2026 with coding-agent assistance. The four tasks have no client data or imported upstream source. The repository has no separate licence grant for these exercises. The scope of the search task is a reducer, without a DOM or layout test.

Cases and reference fixes are public. The starter omits them to reduce accidental exposure. Memorisation, input lookup tables and access to a second checkout can compromise the exercise. Reversing the input order detects only some shortcuts. An independent party has not audited every expected value. The SQL test suite checks the reference against a second implementation using a bounded per-second clock.

Each task directory includes the brief, fixture, named cases, partial fix, reference and baseline failure record. The [manifest](../docs/pack/pack-01.json) records SHA-256 digests and control results. Use the same Git commit when comparing receipts. Before the first series, maintainers can rebuild reviewed controls with `python3 scripts/battle.py self-test --record`. Once a series references this pack, publish changes as a new revision and preserve the original.

## Before the first public match

These are proposed next steps. No series has been registered on this pack.

1. Publish a disposable runner that separates the agent from the verifier and the answer key. Test that the agent cannot read either from the grading checkout. Verify the network policy and exclude credentials from grading.
2. Freeze one paired comparison in a [series plan](../templates/series.md). For example, vary reasoning effort on one model and client, interleave the runs and record at least three attempts per configuration per task. Keep pilot outcomes separate. Four exercises can expose failure modes but give little evidence for a general ranking.
3. Validate complete attempt records from contributors, including missing attempts and original failures. A matching receipt proves that a submission produced a particular result. It cannot establish who wrote it or what context they saw.
4. Add an independently maintained conformance suite or regression from a pinned upstream commit once redistribution terms are clear. Record the licence, source revision and any adaptations with the task.
