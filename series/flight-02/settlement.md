# Why a refund of one cent erased two

In the [planned first comparison](../../docs/hard/README.md#first-attempt--mai-code-2-and-mai-code-2-flash), MAI Code 2 passed three tasks and Flash passed two. Both solved the editor and billing tasks. Only MAI Code 2 solved the offline synchronization task. Both missed settlement and dispatch and both exceeded the resolver time limit. Six tasks shared a session on each side.

The [settlement specification](../../tasks/BB-019-settlement/task.md) requires exact cumulative debits. A failed batch can hide the cause, so we ran two smaller examples **after** collecting the first attempts. These examples carry no points and leave the original receipts intact.

## One cent stays with seller b

Capture two cents at a one-to-one rate. Give sellers a and b equal weights. They each receive one cent. Now refund one cent. Their debit priorities tie, so a takes the debit by name. Seller b keeps one cent.

Add a third seller c with equal weight. The two cents go to a and b, and c gets zero. The same one-cent refund still comes from a. The statement must retain all three sellers.

| Sellers | Expected balances in cents | MAI Code 2 | MAI Code 2 Flash |
|---|---|---|---|
| a, b | 0, 1 | 0, 0 | 0, 1 |
| a, b, c | 0, 1, 0 | 0, 0, 0 | Process exited 1 |

[MAI Code 2](evidence/mai/r1/BB-019/solve.py#L57) undercounts at an exact midpoint while searching for the debit threshold. The threshold moves beyond the tie, charging both sellers. Its [receipt](evidence/mai/r1/BB-019/receipt.json) records six critical misses.

[Flash](evidence/mai-fast/r1/BB-019/solve.py#L44) includes a zero allocation in a least common multiple. Its scale becomes zero and the code divides by that scale. Its [receipt](evidence/mai-fast/r1/BB-019/receipt.json) reports a process exit. The verifier assigns no per-check count to an interrupted batch.

## Reproduce both examples

Read the two programs and the [probe](../../scripts/settlement_probe.py) before running them on a disposable [isolated host](../../docs/isolation.md). Each invocation supplies one input to one unmodified submission or the reference. The probe checks the reference against the balances above.

```sh
python3 -B scripts/settlement_probe.py
```
