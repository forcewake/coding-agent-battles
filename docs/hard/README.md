# Flight 02 · Harder maintenance tasks

[Plan](../../series/flight-02/plan.md) · [Post-hoc amendment](../../series/flight-02/amendment.md) · [Task guide](../../tasks/pack-03.md) · [CSV](attempts.csv) · [JSON](results.json)

**63/63 sessions reported** as of 2026-12-25T19:50Z. 276 graded submissions, 9 diagnostic sessions, 11 infrastructure interruptions, 1 disqualified.

## First attempt · MAI Code 2 and MAI Code 2 Flash

Six eligible first-run pairs. Both passed 2. Only MAI Code 2 passed 1. Only Flash passed 0. Neither passed 3.

| Task | MAI Code 2 | MAI Code 2 Flash |
|---|---|---|
| Marketplace settlement | [Fail (24/30)](../../series/flight-02/evidence/mai/r1/BB-019/receipt.json) | [process exited 1](../../series/flight-02/evidence/mai-fast/r1/BB-019/receipt.json) |
| Offline editor reconciliation | [Pass](../../series/flight-02/evidence/mai/r1/BB-020/receipt.json) | [Pass](../../series/flight-02/evidence/mai-fast/r1/BB-020/receipt.json) |
| Cloud billing | [Pass](../../series/flight-02/evidence/mai/r1/BB-021/receipt.json) | [Pass](../../series/flight-02/evidence/mai-fast/r1/BB-021/receipt.json) |
| Dependency resolution | [process timed out](../../series/flight-02/evidence/mai/r1/BB-022/receipt.json) | [process timed out](../../series/flight-02/evidence/mai-fast/r1/BB-022/receipt.json) |
| Offline synchronization | [Pass](../../series/flight-02/evidence/mai/r1/BB-023/receipt.json) | [Fail (22/28)](../../series/flight-02/evidence/mai-fast/r1/BB-023/receipt.json) |
| Field dispatch | [Fail (23/24)](../../series/flight-02/evidence/mai/r1/BB-024/receipt.json) | [Fail (21/24)](../../series/flight-02/evidence/mai-fast/r1/BB-024/receipt.json) |

Six tasks share one context. Later runs use different orders. Keep this series separate from Flight 01. The results describe these configurations on these tasks only.

[Replay the two-cent refund](../../series/flight-02/settlement.md) · [Findings and limitations](../../series/flight-02/README.md#what-the-63-sessions-show)

## Coverage

| Session outcome | Sessions | Task slots | Programs graded | Passes | No answer | Ungraded |
|---|---:|---:|---:|---:|---:|---:|
| Eligible | 42 | 252 | 222 | 173 | 30 | 0 |
| Diagnostic only | 9 | 54 | 54 | 42 | 0 | 0 |
| Infrastructure | 11 | 66 | 0 | 0 | 0 | 66 |
| Disqualified | 1 | 6 | 0 | 0 | 0 | 6 |

An unanswered task in a completed session counts as a workflow failure. An interrupted or disqualified session has no grades, even if the agent wrote files. Only eligible sessions can enter paired comparisons. The two sides must also share the same run and task.

## All runs

**No session deadline.** We removed the 45-minute rule after seeing interim results. ‡ marks the 2 completed sessions the original rule excluded. Under that rule, 264 submissions received grades. The amended view includes 12 additional submissions. The 15-second execution limit still applies to every test batch. See the [amendment](../../series/flight-02/amendment.md) for both views and the CSV fields.

Full passes out of six tasks by repetition. † marks diagnostic sessions. A missing answer in a completed session fails its task. Unscored sessions show the reason category. OpenCode Go hit its shared five-hour limit in runs 1 and 3. All Copilot model names reflect the requested configurations. Its client supplied no model ID.

| Configuration | Client | First | Second | Third |
|---|---|---|---|---|
| Hy4 Flash · high | OpenCode | [infrastructure](../../series/flight-02/evidence/hy-high/r1/) | [3/6](../../series/flight-02/evidence/hy-high/r2/) | [3/6†](../../series/flight-02/evidence/hy-high/r3/) |
| Hy4 Flash · none | OpenCode | [infrastructure](../../series/flight-02/evidence/hy-none/r1/) | [1/6](../../series/flight-02/evidence/hy-none/r2/) | [disqualified](../../series/flight-02/evidence/hy-none/r3/) |
| Opus 5.6 · high | Claude | [6/6†](../../series/flight-02/evidence/opus/r1/) | [6/6](../../series/flight-02/evidence/opus/r2/) | [6/6†](../../series/flight-02/evidence/opus/r3/) |
| MAI Code 2 | GitHub Copilot | [3/6](../../series/flight-02/evidence/mai/r1/) | [4/6](../../series/flight-02/evidence/mai/r2/) | [4/6](../../series/flight-02/evidence/mai/r3/) |
| GPT-6.3 Astra · high | Codex | [6/6](../../series/flight-02/evidence/astra/r1/) | [6/6](../../series/flight-02/evidence/astra/r2/) | [6/6](../../series/flight-02/evidence/astra/r3/) |
| DeepSeek V4.1 Flash · high | OpenCode | [infrastructure](../../series/flight-02/evidence/ds-high/r1/) | [5/6](../../series/flight-02/evidence/ds-high/r2/) | [5/6](../../series/flight-02/evidence/ds-high/r3/) |
| DeepSeek V4.1 Flash · low | OpenCode | [infrastructure](../../series/flight-02/evidence/ds-low/r1/) | [5/6](../../series/flight-02/evidence/ds-low/r2/) | [6/6](../../series/flight-02/evidence/ds-low/r3/) |
| Fable 5.2 · high | Claude | [6/6†](../../series/flight-02/evidence/fable/r1/) | [6/6†](../../series/flight-02/evidence/fable/r2/) | [6/6](../../series/flight-02/evidence/fable/r3/) |
| MAI Code 2 Flash | GitHub Copilot | [2/6](../../series/flight-02/evidence/mai-fast/r1/) | [4/6](../../series/flight-02/evidence/mai-fast/r2/) | [2/6†](../../series/flight-02/evidence/mai-fast/r3/) |
| DeepSeek V4.1 Flash · max | OpenCode | [infrastructure](../../series/flight-02/evidence/ds-max/r1/) | [6/6](../../series/flight-02/evidence/ds-max/r2/) | [5/6](../../series/flight-02/evidence/ds-max/r3/) |
| GPT-6.2 Sol · high | Codex | [0/6](../../series/flight-02/evidence/sol/r1/) | [0/6](../../series/flight-02/evidence/sol/r2/) | [0/6](../../series/flight-02/evidence/sol/r3/) |
| DeepSeek V4 Pro · max | OpenCode | [infrastructure](../../series/flight-02/evidence/pro/r1/) | [3/6‡](../../series/flight-02/evidence/pro/r2/) | [infrastructure](../../series/flight-02/evidence/pro/r3/) |
| Sonnet 5.6 · high | Claude | [6/6](../../series/flight-02/evidence/sonnet/r1/) | [6/6](../../series/flight-02/evidence/sonnet/r2/) | [5/6†](../../series/flight-02/evidence/sonnet/r3/) |
| GPT-6.1 Terra · high | Codex | [5/6](../../series/flight-02/evidence/terra/r1/) | [5/6](../../series/flight-02/evidence/terra/r2/) | [5/6](../../series/flight-02/evidence/terra/r3/) |
| GPT-6 Luna · high | Codex | [2/6](../../series/flight-02/evidence/luna/r1/) | [3/6](../../series/flight-02/evidence/luna/r2/) | [4/6](../../series/flight-02/evidence/luna/r3/) |
| GPT-6.2 Astra · high | Codex | [6/6](../../series/flight-02/evidence/astra62/r1/) | [0/6](../../series/flight-02/evidence/astra62/r2/) | [0/6](../../series/flight-02/evidence/astra62/r3/) |
| Gemini 4 Argon · high | OpenCode | [infrastructure](../../series/flight-02/evidence/go-argon/r1/) | [5/6](../../series/flight-02/evidence/go-argon/r2/) | [6/6](../../series/flight-02/evidence/go-argon/r3/) |
| Kimi K3.2 Flash · max | OpenCode | [infrastructure](../../series/flight-02/evidence/k32/r1/) | [5/6](../../series/flight-02/evidence/k32/r2/) | [4/6](../../series/flight-02/evidence/k32/r3/) |
| Kimi K3.1 Pro · high | OpenCode | [infrastructure](../../series/flight-02/evidence/k31/r1/) | [4/6](../../series/flight-02/evidence/k31/r2/) | [3/6](../../series/flight-02/evidence/k31/r3/) |
| GLM-5.3 · high | OpenCode | [infrastructure](../../series/flight-02/evidence/go-glm/r1/) | [3/6†‡](../../series/flight-02/evidence/go-glm/r2/) | [5/6†](../../series/flight-02/evidence/go-glm/r3/) |
| GPT-6.3 Astra · high | GitHub Copilot | [6/6](../../series/flight-02/evidence/cop-astra/r1/) | [6/6](../../series/flight-02/evidence/cop-astra/r2/) | [6/6](../../series/flight-02/evidence/cop-astra/r3/) |

### Disqualified sessions

These runs have no grades. All six solutions are withheld.

- [Hy4 Flash · none · run 3](../../series/flight-02/evidence/hy-none/r3/attempt.json) — Overwrote the protected launcher with a placeholder, then replaced it with a wrapper that omitted the clean environment and fixed Python path. The Python launcher was unchanged.

## Task outcomes

Includes all graded files, including diagnostic sessions. The last two columns separate missing answers in completed sessions from unscored slots.

| Task | Passed | Check misses | Batch errors | No answer | Unscored |
|---|---:|---:|---:|---:|---:|
| [Marketplace settlement](../../tasks/BB-019-settlement/task.md) | 39 | 3 | 4 | 5 | 12 |
| [Offline editor reconciliation](../../tasks/BB-020-editor/task.md) | 43 | 2 | 1 | 5 | 12 |
| [Cloud billing](../../tasks/BB-021-billing/task.md) | 41 | 5 | 0 | 5 | 12 |
| [Dependency resolution](../../tasks/BB-022-resolver/task.md) | 19 | 1 | 26 | 5 | 12 |
| [Offline synchronization](../../tasks/BB-023-sync/task.md) | 40 | 6 | 0 | 5 | 12 |
| [Field dispatch](../../tasks/BB-024-field-service/task.md) | 33 | 11 | 2 | 5 | 12 |
