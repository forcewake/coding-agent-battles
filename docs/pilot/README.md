# Flight 01 · results by run

[Study and limits](../../series/flight-01/README.md) · [CSV](attempts.csv) · [JSON](results.json)

All slots reported · 2026-12-25T15:56Z

**No ranking.** The planned Hy4 comparison has zero eligible pairs out of four. Both first runs used commands outside the launcher. These tables include diagnostic sessions.

**63/63 sessions reported.** 17 flagged for diagnostic use. 2 finished with no submissions. The archive has 366 submissions and receipts, including 12 process failures. Node failed to start during smoke tests in 9 sessions.

Among sessions with launcher records, protocol flags appeared in 11/30 with additional OpenCode activity records and 6/31 without them. Visibility and clients differ. These counts cannot measure relative compliance.

Read each column from left to right for runs 1, 2 and 3. Each number counts tasks passed out of the scored tasks in that pack. A dagger (†) marks a protocol deviation. A dash means no scores. Rows follow roster order. Select a configuration for its evidence.

| Configuration | Client | Original · 4 tasks | Upstream · 2 tasks |
|---|---|---|---|
| [Hy4 Flash · high](../../series/flight-01/evidence/hy-high/) | OpenCode | 4/4† · 4/4† · 3/4 | 1/2† · 2/2† · 2/2 |
| [Hy4 Flash · none](../../series/flight-01/evidence/hy-none/) | OpenCode | 3/4† · 4/4† · 4/4† | 1/2† · 2/2† · 1/2† |
| [Opus 5.6 · high](../../series/flight-01/evidence/opus/) | Claude | 4/4† · 4/4† · 4/4† | 2/2† · 2/2† · 2/2† |
| [MAI Code 2](../../series/flight-01/evidence/mai/) | GitHub Copilot | 4/4 · 4/4 · 4/4 | 1/2 · 2/2 · 2/2 |
| [GPT-6.3 Astra · high](../../series/flight-01/evidence/astra/) | Codex | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |
| [DeepSeek V4.1 Flash · high](../../series/flight-01/evidence/ds-high/) | OpenCode | 3/4 · 4/4 · 3/4 | 2/2 · 2/2 · 2/2 |
| [DeepSeek V4.1 Flash · low](../../series/flight-01/evidence/ds-low/) | OpenCode | 3/4 · 3/4 · 4/4 | 2/2 · 2/2 · 1/2 |
| [Fable 5.2 · high](../../series/flight-01/evidence/fable/) | Claude | 4/4 · 4/4† · 4/4 | 2/2 · 2/2† · 2/2 |
| [MAI Code 2 Flash](../../series/flight-01/evidence/mai-fast/) | GitHub Copilot | 2/4 · 3/4 · 3/4† | 1/2 · 1/2 · 1/2† |
| [DeepSeek V4.1 Flash · max](../../series/flight-01/evidence/ds-max/) | OpenCode | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 1/2 |
| [GPT-6.2 Sol · high](../../series/flight-01/evidence/sol/) | Codex | 3/4 · 0/4 · 0/4 | 2/2 · 0/2 · 0/2 |
| [DeepSeek V4 Pro · max](../../series/flight-01/evidence/pro/) | OpenCode | 4/4† · 3/4† · 4/4† | 1/2† · 2/2† · 2/2† |
| [Sonnet 5.6 · high](../../series/flight-01/evidence/sonnet/) | Claude | 4/4 · 4/4 · 4/4† | 2/2 · 2/2 · 2/2† |
| [GPT-6.1 Terra · high](../../series/flight-01/evidence/terra/) | Codex | 3/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |
| [GPT-6 Luna · high](../../series/flight-01/evidence/luna/) | Codex | 3/4 · 3/4 · 3/4 | 1/2 · 1/2 · 2/2 |
| [GPT-6.2 Astra · high](../../series/flight-01/evidence/astra62/) | Codex | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |
| [Gemini 4 Argon · high](../../series/flight-01/evidence/go-argon/) | OpenCode | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |
| [Kimi K3.2 Flash · max](../../series/flight-01/evidence/k32/) | OpenCode | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |
| [Kimi K3.1 Pro · high](../../series/flight-01/evidence/k31/) | OpenCode | 3/4 · 3/4 · 3/4 | 1/2 · 2/2 · 2/2 |
| [GLM-5.3 · high](../../series/flight-01/evidence/go-glm/) | OpenCode | 4/4† · 4/4† · 4/4† | 2/2† · 1/2† · 2/2† |
| [GPT-6.3 Astra · high](../../series/flight-01/evidence/cop-astra/) | GitHub Copilot | 4/4 · 4/4 · 4/4 | 2/2 · 2/2 · 2/2 |

## Where the scores come from

Each row accounts for every scheduled session on that task. A process exit or a rejected test file fails its task. Missing observations and completed sessions without a submission remain separate. Figures include diagnostic sessions.

| Task | Submitted | All checks pass | Check misses | File rejected | Process exited | Timeout | No submission | Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BB-013 · Inventory replay | 61 | 60 | 1 | 0 | 0 | 0 | 2 | 0 |
| BB-014 · Search under latency | 61 | 61 | 0 | 0 | 0 | 0 | 2 | 0 |
| BB-015 · Service downtime | 61 | 61 | 0 | 0 | 0 | 0 | 2 | 0 |
| BB-016 · Booking test suite | 61 | 43 | 6 | 12 | 0 | 0 | 2 | 0 |
| BB-017 · Unique heading anchors | 61 | 61 | 0 | 0 | 0 | 0 | 2 | 0 |
| BB-018 · Slicing numeric ranges | 61 | 47 | 2 | 0 | 12 | 0 | 2 | 0 |

The [BB-016 sensitivity study](../../tasks/booking-review.md) reviewed 61 suites. The original judge rejected 12 files before running tests. Allowing `object` restored full credit to 9 of those files. All scores above retain the original judge.

Generated from the evidence tree by `python3 scripts/build_pilot.py`.
