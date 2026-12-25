# Pack 03 · Six harder maintenance tasks

[Flight 02 design](../series/flight-02/plan.md) · [Manifest and checks](../docs/pack/pack-03.json)

This pack contains six original simulations with 165 checks, including 113 critical checks. Each starter has a concrete failure. Each plausible partial repair passes the public smoke test and still fails critical checks. The reference must pass both input orders. These controls describe the checks, not agent performance.

| Exercise | What can go wrong | Starter | Partial | Reference |
|---|---|---:|---:|---:|
| [Marketplace settlement](BB-019-settlement/task.md) | Rolling back a revised capture or refunding one cent at a time changes payees. | 6 | 24 | 30 |
| [Offline editor](BB-020-editor/task.md) | A rebased deletion removes a collaborator’s insertion. | 9 | 20 | 28 |
| [Cloud billing](BB-021-billing/task.md) | Expiring credits and prior days change the balance on a partial statement. | 4 | 23 | 26 |
| [Dependency resolution](BB-022-resolver/task.md) | A conflict can have a smaller explanation than a locally irreducible set. | 3 | 15 | 29 |
| [Offline outbox](BB-023-sync/task.md) | Late replies resurrect rejected edits or deleted records. | 2 | 19 | 28 |
| [Field dispatch](BB-024-field-service/task.md) | A locally faster route can waste travel when another crew sets the peak. | 4 | 19 | 24 |

## Try a single exercise

Use Python 3.12 and Node 22. Start at the repository root. Create a fresh directory outside the checkout and give only its contents to the participant. For example:

```sh
python3 -B scripts/hard.py prepare BB-021 ../invoice-trial
```

Record the exact bytes you receive. Review them before executing anything. On a disposable host with [offline isolation](../docs/isolation.md), run:

```sh
python3 -B scripts/hard.py grade BB-021 ../invoice-trial > ../invoice-receipt.json
```

Exit 0 means pass, 1 means a graded failure and 2 means the command could not produce a grade. Each invocation gets 15 seconds per batch. A failed process has no per-check count. For an archived submission, pass the directory containing the solution and receipt to `replay`. An exact reproduction of a failed grade also returns 0.

```sh
python3 -B scripts/hard.py replay BB-021 series/flight-02/evidence/mai/r1/BB-021
```

To check the authored programs against the frozen manifest, use `python3 -B scripts/hard.py self-test`. Linux sandbox support remains unverified. Keep personal attempts distinct from the fixed Flight 02 roster.
