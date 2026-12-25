# Coding Agent Battles

A public benchmark logbook for people choosing a coding agent. Compare two configurations on the same tasks, open a failed check, and inspect the submitted code or the recorded costs where available. Every series has its own scope and evidence.

**[Open the logbook](https://forcewake.github.io/coding-agent-battles/)** · [Methodology](METHODOLOGY.md) · [Data dictionary](docs/rounds/README.md) · [June audit](docs/audit/legacy-reconciliation.md) · [Contribute or challenge a result](CONTRIBUTING.md)

## Flight 02 · Where do the same agents struggle?

[Results by run](docs/hard/README.md) · [Interactive comparison](https://forcewake.github.io/coding-agent-battles/hard/) · [Plan and replay](series/flight-02/README.md) · [Attempts, CSV](docs/hard/attempts.csv) · [Evidence index, JSON](docs/hard/results.json)

The same 21 configurations face six new tasks in three rotating orders. Reconcile concurrent edits, settle refunds across exchange rates, apply expiring credits, resolve dependencies, synchronize an outbox and schedule field crews. [Pack 03](tasks/pack-03.md) contains 165 checks, including 113 critical checks. Each partial repair passes its smoke test while failing the full evaluation.

**[All 63 sessions are accounted for](docs/hard/README.md#coverage).** The first MAI Code 2 comparison came down to [how many edits could be in flight](series/flight-02/README.md#what-decided-the-first-pair). The hardest task across the round was [dependency resolution](series/flight-02/resolver.md). Of 37 eligible programs, 21 timed out. [See which configurations repeated their results](series/flight-02/README.md#what-the-63-sessions-show).

Read the first attempt separately. Runs two and three show how results change with order and a fresh context. After seeing interim results we [removed the agent deadline](series/flight-02/amendment.md). The viewer also shows the original 45-minute rule. Both views keep the 15-second limit per program batch and distinguish unanswered tasks, wrong answers, execution errors and provider outages.

**[Why a refund of one cent erased two](series/flight-02/settlement.md)** · Replay two small counterexamples from the first MAI comparison. The original grades stay fixed.

## Flight 01 · Can an agent repeat the result?

[Read the pilot](series/flight-01/README.md) · [Results by run](docs/pilot/README.md) · [Interactive comparison](https://forcewake.github.io/coding-agent-battles/pilot/) · [All attempts, CSV](docs/pilot/attempts.csv) · [Full data, JSON](docs/pilot/results.json)

**63 sessions, 366 submissions, 366 reproduced grades.** We ran six tasks three times for each of 21 configurations across Codex, Claude, GitHub Copilot and OpenCode Go. Two sessions requested confirmation and submitted nothing. We flagged 17 sessions for protocol deviations and kept them visible. Choose two configurations to compare the same tasks in the same position, then open a cell for the code, checks and replay command.

The [task breakdown](docs/pilot/README.md#where-the-scores-come-from) shows where the tests had room to distinguish submissions. All 61 entries passed search, downtime SQL and heading anchors. On numeric ranges, 47 passed, two returned wrong answers and [12 exited before returning a batch](series/flight-01/range-exits.md).

**The planned Hy4 comparison has zero eligible pairs.** Both first sessions listed their workspace outside the launcher. The none session also tried a no-op edit of the launcher. Our booking judge rejected a legitimate way to test an unknown ID. In the [correction study](tasks/booking-review.md), nine of the 12 rejected files passed every check when we allowed Python’s `object()`. Every original grade remains available.

## Try a task with your own agent

[Pack 01](tasks/pack-01.md) adds four public exercises and 63 named checks. Reconstruct stock from late deliveries, repair stale search results, calculate service downtime or write tests for a booking calendar. In each exercise a partial fix passes smoke while leaving a critical defect. [Pack 02](tasks/pack-02.md) adds two standalone adaptations of real fixes to slugify and more-itertools. Together Packs 01 and 02 contain 95 checks, including 51 critical checks.

```sh
python3 scripts/battle.py self-test
python3 scripts/battle.py prepare BB-013 ../try-BB-013
```

Give the agent only the new directory. Review its change before running the [grade and replay commands](tasks/pack-01.md#3-grade-and-reproduce). The [comparison page](https://forcewake.github.io/coding-agent-battles/pack/) can read two grading receipts locally. The starter, partial and reference examples calibrate the verifier. They are separate from agent results.

**Writing booking tests?** Use [BB-016.1](tasks/booking-v2.md) for a fresh run. The updated brief names the restrictions, the smoke test checks them, and each receipt records the judge status for every check. Keep its scores separate from the original pilot.

## Earlier series

| Series | What ran | What you can check here |
|---|---|---|
| [Field tasks](docs/rounds/field-14/round.json) · December 2026 | 14 tasks × 6 configurations. Six short briefs and eight structured assignments. | [84 first attempts](docs/rounds/field-14/attempts.csv), including per-check misses, cost inputs and two rubric-scored memos per configuration |
| [Browser lab](docs/rounds/browser-3/round.json) · December 2026 | 3 tasks × 3 configurations. An editable UI, a screenshot review and Playwright from a demo script. | [9 first attempts and 2 linked repairs](docs/rounds/browser-3/attempts.csv) |
| [June archive](https://forcewake.github.io/coding-agent-battles/archive.html) · June 2026 | 12 fixtures × 6 configurations. Two scenarios show reruns. | [Fixtures](tasks/), [patches and test evidence](runs/), [audit corrections](docs/audit/legacy-reconciliation.md) |

The two December entries in this table are retrospective public extracts. Their submissions, session logs and private fixtures stay private. You can recalculate the comparisons here. Independent replication needs a public task, frozen verifier and public evidence. [Part B of the methodology](METHODOLOGY.md#part-b-prospective-policy-for-new-reports) sets those requirements for future preregistered reports.

## Where a single score would mislead

- **Speed and cost moved in opposite directions.** On the 14 field tasks, Hy4 Flash at `none` had a median of 111.3s against 158.9s at `high`. It made 449 model calls against 356, with an estimated total of $0.16665 against $0.15276. Both passed every check on seven tasks. Only high passed on three more. Neither did on the other four.
- **A repair changes the answer.** In the [browser comparison](https://forcewake.github.io/coding-agent-battles/#set=browser-3&a=hy-high&b=ds-high&task=play), both Hy4 configurations wrote tests that failed on a healthy page. Only high recovered on a second attempt. DeepSeek V4.1 Flash high passed on the first attempt.
- **The archive hit a ceiling.** Five configurations passed all 12 June tasks. The audit confirmed 70 of 72 passes across the full set and found double-counting in the Codex estimate. Correcting it moves the estimate for 60 metered runs from $8.174332 to $7.571362. Twelve costs remain unknown.

These are individual observations. No general ranking follows from one attempt per task. Prices are estimates under recorded rates. Run dates, scaffold versions, concurrent load, token accounting and available tools matter.

## Verify from a clean checkout

Use Python 3.11+ and Node.js 20+. These checks need no packages, agent accounts or network. They check published evidence, grading tools and the bundled controls.

```sh
python3 scripts/check_public_data.py
python3 scripts/battle.py self-test
python3 scripts/build_logbook.py --check
python3 scripts/community.py validate
python3 scripts/build_pilot.py --check
python3 scripts/build_hard.py --check
python3 scripts/verify_legacy.py
python3 -m unittest discover -s tests
node --check docs/app.js
node --check docs/rounds/data.js
node --check docs/logbook.js
node --check docs/pack/data.js
node --check docs/pack/upstream.js
node --check docs/pack/viewer.js
node --check docs/pilot/data.js
node --check docs/pilot/viewer.js
node --check docs/hard/data.js
node --check docs/hard/viewer.js
node --test tests/*.test.cjs
```

These commands never execute pilot submissions. For a fresh grade, review the source first and use a disposable host with [offline isolation](docs/isolation.md). This example runs one submission and checks its receipt.

```sh
python3 -B scripts/replay_flight.py --config hy-high --repetition 1 --task BB-013
```

The legacy verifier prints `PASS WITH KNOWN DEFECTS` when the documented discrepancies match. New drift fails verification. The public data check scans the public exercise files, pilot evidence and viewers, December exports and the 12 redacted legacy logs. It is a heuristic guardrail, with no claim of complete detection. Earlier Git history still contains the original identifiers.

Open [docs/index.html](docs/index.html) locally to use the December viewer offline. The URL fragment keeps the task set, both configurations, metric, filter and open row. The viewer can exclude the two judgment tasks from all its totals. The June archive uses HTTP to load its historical data.

## Add evidence

[Submit a configuration](community/README.md) · [Contribution guide](CONTRIBUTING.md) · [Correction form](https://github.com/forcewake/coding-agent-battles/issues/new?template=result-correction.yml) · [Series plan](templates/series.md)

Publish a protocol before running a new series. Keep unsuccessful attempts and preserve the original when a repair or correction follows. Do not copy raw private logs into a public report.

Related project · [hermes-conductor](https://github.com/forcewake/hermes-conductor) explores how a controller coordinates agents.
