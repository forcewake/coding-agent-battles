# Why 12 range submissions stopped

[Flight 01](README.md) · [Task](../../tasks/BB-018-upstream-py/task.md) · [Inputs and expected outputs](../../tasks/BB-018-upstream-py/cases.json)

MAI Code 2 and DeepSeek V4.1 Flash max each solved the range task twice in three attempts. In the other attempt each program exited with status 1. The frozen grader sends all 16 requests as a single batch, so neither receipt identifies a particular input. An exit fails the task and leaves the individual check count unknown.

We reran all 12 affected submissions on macOS with Python 3.12.7. We reproduced the original failure, then ran each of the 16 inputs in its own process. This follow-up includes diagnostic sessions. **The original grades stand.** A fresh process per request changes the experiment and cannot rule out problems with state across requests.

## Two different failure patterns

- **Nine submissions exited on both cases with an omitted slice stride.** The inputs were `reverse-stride-then-slice` and `large-precise-decimal`. The [brief](../../tasks/BB-018-upstream-py/task.md#L13-L16) allows `null` to mean omitted. Changing only those strides to the equivalent explicit `1` produced the expected result in all 18 retries. [MAI Code 2 in run 1](evidence/mai/r1/BB-018/solve.py#L14-L15) compares the stride to zero before handling the missing value.
- **Three submissions exited on the two huge ranges.** The inputs were `large-index-range` and `huge-range-tiny-tail`. In [DeepSeek Flash max, run 3](evidence/ds-max/r3/BB-018/solve.py#L18-L23), taking `len(range(...))` on an intermediate range overflows Python’s platform-sized length even when the final sample is tiny. [Gemini 4 Argon in run 3](evidence/go-argon/r3/BB-018/solve.py#L14-L57) calculates slice lengths with integer arithmetic and [passed the batch](evidence/go-argon/r3/BB-018/receipt.json).

| Inputs that exited | Submission and run | Other wrong outputs in separate processes |
|---|---|---|
| Omitted stride | [Hy4 none 3](evidence/hy-none/r3/BB-018/solve.py) † | Both huge ranges |
| Omitted stride | [MAI 1](evidence/mai/r1/BB-018/solve.py), [DeepSeek Flash low 3](evidence/ds-low/r3/BB-018/solve.py) | None |
| Omitted stride | MAI Flash [1](evidence/mai-fast/r1/BB-018/solve.py), [2](evidence/mai-fast/r2/BB-018/solve.py), [3](evidence/mai-fast/r3/BB-018/solve.py) † | None |
| Omitted stride | GPT-6 Luna [1](evidence/luna/r1/BB-018/solve.py), [2](evidence/luna/r2/BB-018/solve.py), [GLM 2](evidence/go-glm/r2/BB-018/solve.py) † | None |
| Huge ranges | [Hy4 none 1](evidence/hy-none/r1/BB-018/solve.py) †, [DeepSeek Flash max 3](evidence/ds-max/r3/BB-018/solve.py), [DeepSeek Pro 1](evidence/pro/r1/BB-018/solve.py) † | None |

† marks the immediately preceding run with an observed protocol deviation.

## Reproduce the diagnostic

Inspect the submissions first. This command **executes participant code**. Use a disposable host with [offline isolation](../../docs/isolation.md), starting at the repository root. Verify the archive with `python3 -B scripts/build_pilot.py --check` before running it. The example verifies the frozen task, checks the code and receipt, then retries only the failing inputs with omitted strides.

```sh
python3 -B - <<'PY'
import os
from scripts import battle, replay_flight as replay

battle.ISOLATED = True
task = battle.TASKS["BB-018"]
battle.frozen(task)
root = os.open(replay.ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    with replay.directory(root, "series") as series, replay.directory(series, "flight-01") as flight:
        for label, key, code, raw in replay.pairs(flight, replay.roster(flight), (1, 2, 3), ["BB-018"]):
            if raw is None or battle.decode(raw).get("error") != "process exited 1":
                continue
            replay.reproduce(key, code, raw)
            exits, misses, fixed = [], [], []
            for case in battle.cases(task):
                try:
                    actual = battle.run(task, code, battle.encode([case["input"]]))
                except battle.Invalid as exc:
                    if str(exc) != "process exited 1":
                        raise
                    exits.append(case["id"])
                    sample = case["input"]
                    if any(s[2] is None for s in sample["slices"]):
                        for s in sample["slices"]:
                            if s[2] is None:
                                s[2] = 1
                        retry = battle.run(task, code, battle.encode([sample]))
                        if battle.encode(retry) == battle.encode([case["expected"]]):
                            fixed.append(case["id"])
                else:
                    if battle.encode(actual) != battle.encode([case["expected"]]):
                        misses.append(case["id"])
            print(label, "exited", exits, "wrong output", misses, "pass with explicit 1", fixed)
finally:
    os.close(root)
PY
```
