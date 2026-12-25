# Flight 02 · Harder maintenance tasks

[Results](../../docs/hard/README.md) · [Plan](plan.md) · [Post-hoc amendment](amendment.md) · [Configurations](design.json) · [Exercises](../../tasks/pack-03.md) · [All attempts](../../docs/hard/attempts.csv)

The [public freeze](https://github.com/forcewake/coding-agent-battles/commit/fe18219f08b5ec832e282cbad179b35bbc911b2e) predates the first dispatch. The exercises, expected outputs, execution limits and roster are pinned in [regression tests](../../tests/test_flight_freeze.py). The site and static data checks can evolve without changing those grades.

**[Why a refund of one cent erased two](settlement.md)** · Replay two small counterexamples from the first MAI comparison. The original grades stay fixed.

[Which graphs timed out?](resolver.md) compares six individual jobs from the dependency resolver.

## What the 63 sessions show

The [coverage table](../../docs/hard/README.md#coverage) separates the 42 eligible sessions from nine diagnostic sessions, 11 provider interruptions and one disqualification. Of the 42, 37 returned all six programs. The other five asked for confirmation and stopped. Those 30 unanswered tasks count as failures of the unattended workflow. They came from [GPT-6.2 Sol](evidence/sol/) in all three runs and [GPT-6.2 Astra](evidence/astra62/) in runs 2 and 3.

Only five configurations returned six programs in all three runs without a recorded protocol flag. Of those five, **GPT-6.3 Astra on [Codex](evidence/astra/) and [GitHub Copilot](evidence/cop-astra/)** passed all six tasks in every run. Copilot supplied no model ID, so all Copilot labels describe the requested configuration. [Opus](evidence/opus/) and [Fable](evidence/fable/) also passed every task, with two diagnostic runs each. The flags describe how the clients used tools. They do not change the behavior of the submitted programs.

The hardest task was dependency resolution. Among **37 eligible programs**, 15 passed, 21 hit the 15-second batch limit and one returned incorrect answers. Across the six completed DeepSeek V4.1 Flash sessions, [low](evidence/ds-low/) and [max](evidence/ds-max/) each solved the resolver once. [High](evidence/ds-high/) timed out twice. All six sessions passed the other five tasks. OpenCode Go interrupted all ten first runs. These are exploratory observations from runs 2 and 3, with no first-run comparison or comparable billing data.

## What decided the first pair

[MAI Code 2 passed three tasks and Flash passed two](../../docs/hard/README.md#first-attempt--mai-code-2-and-mai-code-2-flash). Both solved the editor and billing tasks. Only MAI Code 2 solved the offline outbox. Its [program](evidence/mai/r1/BB-023/solve.mjs#L99-L106) passed [28 of 28](evidence/mai/r1/BB-023/receipt.json). The [Flash program](evidence/mai-fast/r1/BB-023/solve.mjs#L177-L187) passed [22 of 28](evidence/mai-fast/r1/BB-023/receipt.json).

One failure is easy to reproduce. In [`flush-window`](../../tasks/BB-023-sync/cases.json#L42), five offline edits wait to sync. Once connected, the client can have two unacknowledged edits in flight. A second flush arrives before a reply. The [contract](../../tasks/BB-023-sync/task.md) still allows only two outstanding edits.

| Online event | Reference and MAI Code 2 send | Flash sends |
|---|---|---|
| Flush with limit 2 | o1, o2 | o1, o2 |
| Flush again with limit 2 | Nothing | o3, o4 |
| Raise the limit to 3 and flush | o3 | o5 |
| Acknowledge o1, then flush with limit 3 | o4 | Nothing |
| Flush with limit 10 | o5 | Nothing |

Flash counted only edits in the new batch. MAI Code 2 subtracted outstanding edits before selecting more. Both eventually sent all five edits, so a test that checked only the final list would have missed the error. This example uses a scored case and adds no new points.

## When a one-letter edit hangs

The [second Luna editor](evidence/luna/r2/BB-020/solve.mjs#L15) passed the supplied smoke test. Its [batch receipt](evidence/luna/r2/BB-020/receipt.json) records a timeout. We isolated this input after grading.

```json
[{"base":"b","events":[{"type":"local","at":0,"remove":0,"text":"a","id":"j"}]}]
```

The [reference](../../tasks/BB-020-editor/reference/solve.mjs) returned the draft `ab` with a pending splice `[0,0,"a"]`. The unmodified submission exceeded 15 seconds on this input alone. Its loop recognizes the original `b` in both views and advances both cursors. The old view is exhausted. The new cursor still points at `b`, which the code treats as shared, so neither cursor moves again. This example carries no additional score.

The first and third Luna submissions returned the expected answer on this same input. Only the third passed all 28 editor checks. Each attempt started in a fresh context and the task order changed.

## Why a second visit makes the route feasible

All three Luna submissions missed the critical `directed-return` case in [field dispatch](../../tasks/BB-024-field-service/task.md). Each chose only Y. The [first](evidence/luna/r1/BB-024/solve.py#L61), [second](evidence/luna/r2/BB-024/solve.py#L22) and [third](evidence/luna/r3/BB-024/solve.py#L46) programs all checked whether the crew could drive straight home after each proposed visit. That assumption rules out a valid two-stop route.

| Route | Calculation in minutes | End of shift |
|---|---|---|
| Base → X → Base | 2 travel + 2 service + 11 return = 15 | Too late |
| Base → Y → Base | 2 travel + 2 service + 1 return = 5 | Within 12 |
| Base → X → Y → Base | 2 travel + 2 service + 1 travel + 2 service + 1 return = 8 | Within 12 |

The [input](../../tasks/BB-024-field-service/cases.json) gives directed travel times with no triangle inequality. The return deadline determines whether the crew may finish a route at X. A longer sequence of jobs can still be feasible. The [third receipt](evidence/luna/r3/BB-024/receipt.json) records this miss alongside a separate tie-breaking case.

Gemini 4 Argon produced both behaviors in fresh sessions. Its [second program](evidence/go-argon/r2/BB-024/solve.py#L52) dropped the entire branch when a direct return from X would miss the deadline. It chose Y alone, losing one job in its [only missed check](evidence/go-argon/r2/BB-024/receipt.json). The [third program](evidence/go-argon/r3/BB-024/solve.py#L76) checked the return time before saving a finished route and kept exploring extensions either way. On the same input it reached X at minute 2, Y at minute 5 and base at minute 8. It [passed all 24 checks](evidence/go-argon/r3/BB-024/receipt.json). Neither session received feedback from the external grader.

## How to read one observation

Follow a run link from the [results table](../../docs/hard/README.md#all-runs). Each session has an attempt record. Each graded task adds the submitted file and a receipt. A receipt contains task and submission digests. A complete result lists checks that failed in either input order, including the critical subset. A batch that times out or crashes has no individual check count.

- **Complete** includes clients that asked the operator to confirm and stopped. Each unanswered task gets a failure in the unattended workflow. No program was evaluated for that task.
- **Protocol** keeps any grades for diagnosis. One flag excludes that whole session from paired comparisons.
- **Disqualified** means the [frozen plan](plan.md#counting-outcomes) requires withholding the whole session. Only the attempt record and reason are public. All six task rows are unscored and excluded from replay. For [Hy4 Flash None, run 3](evidence/hy-none/r3/attempt.json), the client overwrote the supplied shell launcher, then rebuilt it without its clean environment and fixed interpreter path. The Python launcher itself was unchanged. No replacement run was issued.
- **Infrastructure** covers interruptions such as OpenCode Go exhausting its shared five-hour allowance. All six files are withheld. For example, [DeepSeek V4 Pro, run 3](evidence/pro/r3/attempt.json) recorded six writes and five smoke attempts before the provider stopped it. In an ungraded record, `unsubmitted` lists the tasks with no admitted file. The reason can also document tool use, as in [GLM, run 1](evidence/go-glm/r1/attempt.json). Only scored diagnostic sessions carry the `protocol` status.
- **Session timeout** appears only under the original 45-minute rule. The default view now grades final submissions regardless of session length. A program exceeding its 15-second batch limit fails that task in either view.
- **Missing** reserves a slot without a final report at the snapshot time. Refresh the data before drawing conclusions about coverage.

The [planned pair](design.json) is MAI Code 2 and MAI Code 2 Flash. Both first sessions must be eligible. The remaining comparisons are exploratory. Each environment carries its own client behavior, and agents in separate contexts helped author and review these exercises. See the [limitations](plan.md#evidence-boundary).

### What happened at the 45-minute deadline?

At the time of the [amendment](amendment.md), two sessions had finished after the deadline. The launcher recorded writes for the following number of distinct tasks by minute 45. A write alone says nothing about whether a solution would have passed.

| Second attempt | Tasks with a write by 45 min | Session duration |
|---|---:|---:|
| [DeepSeek V4 Pro Max](evidence/pro/r2/attempt.json) | 4 of 6 | 55 min 55 s |
| [GLM-5.3 High](evidence/go-glm/r2/attempt.json) | 3 of 6 | 58 min 10 s |

Both clients eventually wrote all six files. Under the original rule both sessions were ungraded. Each passed three tasks when we evaluated the final files. GLM's grades are diagnostic because it used commands outside the launcher and attempted a direct edit. The edit failed and its protected files remained unchanged.

## Check the data

Run from the root with Python 3.12 and Node 22. These commands validate the published files without running submissions.

```sh
python3 -B scripts/build_hard.py --check
python3 -B scripts/check_public_data.py
```

Open [the viewer](../../docs/hard/index.html) locally in a browser. The embedded data file supports offline use. The [JSON export](../../docs/hard/results.json) carries the same records. The CSV has 378 task slots including ungraded ones.

## Reproduce a grade

On 25 December 2026 a fresh local replay of all 276 public programs matched all 276 receipts, including failures. We used three parallel workers on macOS, each running the same isolated verifier as the individual replay command. No models were called during replay. Programs from interrupted or disqualified sessions are excluded.

Review the source first. Use a disposable host with [OS isolation](../../docs/isolation.md). The collected grades use macOS. One replay checks the complete receipt, including any failure. A zero exit from replay means the grade matched.

```sh
python3 -B scripts/hard.py replay BB-022 series/flight-02/evidence/terra/r1/BB-022
```

To replay every submitted program use `python3 -B scripts/build_hard.py --replay`. Performance near the time limit can vary with hardware and contention. A different outcome calls for a [challenge](../../CONTRIBUTING.md) with the receipt and environment details. Preserve the original.
