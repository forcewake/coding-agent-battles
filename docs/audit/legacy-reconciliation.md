# Legacy corpus reconciliation

This audit checks the numbers published for the 2026-06-22 round (12 scenarios, 6 agents, 72 runs) against the evidence committed in this repository. The audit was done on 2026-12-25. No published numbers were changed.

**The pass/fail results hold up: 70 PASS, 2 FAIL. The cost total does not, and the execution-quality score is not a quality measure.** The round cannot support a ranking of agents.

## Check it yourself

```bash
python3 scripts/verify_legacy.py
python3 -m unittest discover -s tests -p test_legacy.py
```

Both need only Python 3.9 or later, with no packages and no network. The verifier fails if evidence and published data disagree in a new way, or if a defect listed below changes scope. Its success message is `PASS WITH KNOWN DEFECTS`, because the published numbers still contain them.

## What the evidence supports

| Claim | Finding |
|---|---|
| 70 PASS / 2 FAIL | Supported. Verdict, exit code and test-runner summary agree in all 72 runs. |
| Patches are the agents' real output | Consistent. In all 72 runs, fixture plus `diff.patch` equals the committed workspace. No run changed `verify.py` or the tests. |
| Tasks were broken at the start | Supported. All 12 baseline logs show failing tests. |
| Wall times, averages, fastest and cheapest agents | Match the recorded values. See the limits on comparing them below. |
| Claude Code and Pi tokens | Match raw agent output in all 24 runs. The provenance manifest understates Pi, whose raw usage is committed. |
| Codex tokens | Partly checkable. Input plus output matches the agent log in 12 of 12 runs. Cached and reasoning counts have no raw source here. |
| OpenCode and MiMo tokens | Not checkable. The 24 rows are extracts from local stores that were not committed. |
| agy tokens and cost | Not available. Correctly published as `n/a`. |

The audit also included one manual replay, which the verifier does not repeat. The test suites were run directly on copies of all 72 workspaces and 12 fixtures in a local environment separate from the archived run. All 72 results matched the published verdicts, and all 12 fixtures failed.

## Defects in the published numbers

### Codex cost is too high

The published cost charges Codex reasoning tokens twice. They are already part of the output tokens, as shown by the published token totals and by `vendorCost`, which matches the calculation without the extra charge in all 12 runs.

| | Published | Corrected |
|---|---:|---:|
| Codex, 12 runs | $5.870167 | $5.267197 |
| Codex average per run | $0.489181 | $0.438933 |
| All agents with cost data, 60 runs | $8.174332 | $7.571362 |

The overstatement is $0.602970. The cheapest agent in each scenario does not change. The corrected figures use the prices recorded in `site-data.json`; this audit did not check those prices against the vendors' price lists.

### Execution quality only restates verdict and speed

Every score equals 90 for a pass, or 20 for a fail, plus up to 10 points for speed. `patch` is 100 for a pass and 0 for a fail. No patch was reviewed against the rubric in `docs/metrics.md`.

- **`red✓` is not agent behaviour.** The page says the agent captured the failing baseline. The harness captured it once per scenario, and the flag was set to true for all 72 rows.
- **`smoke✓` is mostly unsupported.** It was copied from the verdict. Only BB-001, BB-003 and BB-005 have a smoke step in the verifier, so 53 of the 70 flags have nothing behind them.
- **Speed is not a percentile.** It is scaled between the fastest and slowest run. In BB-009 the fastest run is one that failed.
- **Ties are hidden in the data.** `processBest` names one agent in BB-001, BB-006, BB-008, BB-010 and BB-011, where two or three share the top score. The scenario pages do show the ties.

### "Native" cost is misleading

- **Claude Code:** the value matches $5 / $0.50 / $25 per million tokens in all 12 runs. That is not the GLM-5.2 price, so it is the tool's own estimate and not a bill.
- **Pi and MiMo:** `0.0` means no price was reported. It does not mean the run was free.

### OpenCode token breakdown is incomplete

All 12 rows list fewer tokens than their total. The published cost is reproduced exactly when the missing tokens are charged as output. They are probably reasoning tokens, but no raw source confirms it.

## Limits on interpretation

- **The two failures are not wrong patches.** In BB-005 and BB-009, agy exited normally with an empty diff, and its log ends while it waits for `verify.py`. FAIL is the right verdict for the tool as run. It says little about the model's ability to solve the task.
- **There is one run per agent and task.** Earlier runs of BB-001 and BB-003, still in git history at `562d61c`, had the same verdicts but a different fastest agent in both. agy took 147.8 s on BB-003 in the earlier run and 19.5 s in the published one. The cause is unknown.
- **Wall times were not isolated.** The harness runs several agents at once by default, and log timestamps confirm overlapping runs.
- **Setups were not equal.** All 12 Codex logs show it reading skills from the operator's own plugin cache. Codex and Pi ran at `xhigh` reasoning effort; the setting for the other agents was not recorded.
- **The tasks do not separate the agents.** Five of six passed everything. The tests were visible and editable, and there were no hidden tests.
- **Ten Pi transcripts are cut in the middle.** Their final usage records are complete.
- **Consistency is not authenticity.** The operator produced the evidence and the numbers. The verifier's file digests show that evidence has not changed since this audit, not how it was created.

## Redaction made during this audit

In the 12 `agents/agy/agy-cli.log` files we replaced 24 occurrences of the operator's email, 120 local paths, 204 project and conversation UUIDs (including those embedded in paths), 244 trace IDs and 184 response IDs. Bracketed labels preserve references within each log. Numbering restarts in each file.

The 532 edited lines differ from the original only in these fields. A comparison after masking the fields found the same lines in the same order, including model resolution warnings, timing and completion messages. The verifier pins the redacted files. Earlier commits still contain the original identifiers.

## Changing legacy data

Keep the original values and publish corrections beside them. If a legacy number is corrected in place, the verifier will report `known-defect-gone`. Update the `KNOWN` list in `scripts/verify_legacy.py` and this page in the same change. Update `DIGESTS` only after reviewing why the evidence changed.
