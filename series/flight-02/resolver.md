# Which dependency graphs hit the time limit?

At 16:50 UTC on 25 December 2026, 8 of the first 18 submitted resolvers exceeded 15 seconds. The scored batches stop without individual counts on error. To investigate, we ran the last six [jobs](../../tasks/BB-022-resolver/cases.json) separately for those eight programs. Each job got a fresh process and 15 seconds on the same host. We also ran the reference and the first Codex GPT-6.3 Astra submission as controls.

**Seven programs timed out on the 40-package chain. Six timed out on the nine-package conflict graph.** The hub with 56 packages finished in all eight programs. The number of packages alone tells little about the search cost.

## Isolated observations

Seconds to return the exact expected answer, rounded to milliseconds. A dash means the job exceeded 15 seconds. These are single measurements with concurrent workloads. The programs were selected because a batch timed out. The table cannot estimate a general timeout rate or rank the clients.

| Submission | Groups | Hub | Chain | Conflicts | Cores | Layers |
|---|---:|---:|---:|---:|---:|---:|
| [MAI Code 2 · 1](evidence/mai/r1/BB-022) | 0.166 | 0.637 | — | 13.650 | 4.877 | 1.633 |
| [MAI Code 2 · 2](evidence/mai/r2/BB-022) | 1.972 | 0.407 | — | — | — | 0.766 |
| [MAI Code 2 Flash · 1](evidence/mai-fast/r1/BB-022) | 0.172 | 3.124 | — | — | 2.471 | — |
| [GPT-6.1 Terra · 1](evidence/terra/r1/BB-022) | 0.153 | 1.222 | — | — | 3.399 | 1.902 |
| [GPT-6.1 Terra · 2](evidence/terra/r2/BB-022) | 0.055 | 0.611 | — | 8.260 | 1.094 | 0.610 |
| [GPT-6.1 Terra · 3](evidence/terra/r3/BB-022) | 0.049 | 1.882 | — | — | 2.856 | 1.673 |
| [GPT-6 Luna · 1](evidence/luna/r1/BB-022) | — | 2.663 | — | — | — | 3.377 |
| [Sonnet 5.6 · 3](evidence/sonnet/r3/BB-022) † | 0.061 | 0.128 | 0.146 | — | 0.139 | 0.148 |
| [Astra · 1, Codex](evidence/astra/r1/BB-022) | 0.066 | 0.066 | 0.988 | 0.137 | 0.211 | 0.663 |
| [Reference](../../tasks/BB-022-resolver/reference/solve.py) | 0.143 | 0.062 | 1.631 | 0.207 | 0.305 | 1.186 |

† [Session flag](evidence/sonnet/r3/attempt.json). The diagnostic files help explain runtime behavior. The flag still excludes the session from paired comparisons.

## What to inspect

- **Chain** has 200 releases and four feasible queries. The [first Terra solution](evidence/terra/r1/BB-022/solve.py#L60) groups packages before search and prunes a branch when its accumulated score exceeds the incumbent. [Astra](evidence/astra/r1/BB-022/solve.py#L146) propagates constraints, splits the remaining graph again after fixing choices and bounds the cost of the unfixed packages. This comparison suggests an optimization to test. It does not isolate a causal effect.
- **Conflicts** has 72 releases and five queries. Two require the smallest conflicting set. Even though Sonnet finished Chain in 0.146 seconds, Conflicts alone exceeded its entire batch budget.

## Reproduce one job

Read the source before running the [opt-in probe](../../scripts/resolver_probe.py) on a disposable [isolated host](../../docs/isolation.md). Use a configuration ID, a run number and any job ID. The columns above correspond to `independent-groups`, `hub-over-groups`, `long-coupled-chain`, `dense-slot-conflicts`, `deep-minimum-cores` and `layered-registry`.

```sh
python3 -B scripts/resolver_probe.py terra 1 long-coupled-chain
python3 -B scripts/resolver_probe.py astra 1 long-coupled-chain
```

## Follow-up · Three OpenCode Go submissions

On 25 December at 18:53 UTC we ran two of the same jobs on the third DeepSeek V4.1 Flash submissions. Both sessions used the same task order. Each cell below represents one isolated execution under concurrent load. A time means the answer matched exactly. These probes are separate from the earlier sample and carry no points.

| Run 3 | 40-package chain | Nine-package conflicts | Scored batch |
|---|---:|---:|---|
| [Low](evidence/ds-low/r3/BB-022/receipt.json) | 0.284 s | 1.310 s | 29/29 |
| [High](evidence/ds-high/r3/BB-022/receipt.json) | Over 15 s | 0.772 s | Timed out |

The chain alone exhausted High’s batch budget. [Low](evidence/ds-low/r3/BB-022/solve.py#L467) splits the remaining graph again as choices become fixed. [High](evidence/ds-high/r3/BB-022/solve.py#L461) searches within its original components and prunes against a lower bound. The programs differ in several ways, so these runs cannot isolate the effect of either technique.

[Kimi K3.2 Flash Max](evidence/k32/r3/BB-022/receipt.json) finished both batch orders and passed 16 of 29 checks. The first query in [newest-needed-closure](../../tasks/BB-022-resolver/cases.json#L4) asks to install `web`. The program selected `web 1.1.0` alone. That release requires both `http` and `log`. The expected plan also includes `http 1.4.0` and `log 3.0.0`.

Replay the individual jobs using the same isolation precautions above. The timeout and the incomplete plan produce nonzero exits.

```sh
python3 -B scripts/resolver_probe.py ds-low 3 long-coupled-chain
python3 -B scripts/resolver_probe.py ds-high 3 long-coupled-chain
python3 -B scripts/resolver_probe.py ds-low 3 dense-slot-conflicts
python3 -B scripts/resolver_probe.py ds-high 3 dense-slot-conflicts
python3 -B scripts/resolver_probe.py k32 3 newest-needed-closure
```

These probes leave all receipts unchanged. A passing standalone job does not establish that the full batch fits in the same time budget.
