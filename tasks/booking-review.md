# BB-016 correction study · `object()` as an unknown ID

> For new booking runs, use [BB-016.1](booking-v2.md). Keep the original BB-016 for replication.

This is a separate, non-retroactive study. The [frozen judge](BB-016-test-design/judge.py), the [brief](BB-016-test-design/task.md), the published receipts and the Flight 01 scores do not change. Do not substitute a number from this study for an official score.

## Why

The brief says booking IDs are opaque hashable values. A natural test for an unknown ID is a fresh sentinel:

```python
unknown = object()
assert cal.cancel(unknown) is False
```

The frozen judge refuses any file that uses the name `object`, so every check in that suite gets `invalid-tests` and the suite scores 0/16. The brief lists several forbidden names, then says "and similar names". It does not mention `object`, and the supplied smoke run does not check the rules. The study asks one question: what would the same suites score if this name were allowed?

## The revision

[booking_review.py](../scripts/booking_review.py) builds the revised judge in memory from the frozen source:

1. Remove `object` from `BANNED_NAMES`.
2. Add `object` to `SAFE_NAMES`, the builtins available to a suite.

Both edits are needed. Without the second, the name would raise `NameError`. The script stops unless the frozen source has the first digest below, each replaced line occurs exactly once, and the result has the second digest.

| Judge | SHA-256 |
|---|---|
| Frozen at `92f8aa5` | `4f04575edafc950ef128dac47c67f6fc5da5a267bca49a9400727529403ae091` |
| Revised | `2ba9e28c55fa88d1eaf6fd551e81ad1cf7a49d956f5b8b295fa520e68f44e505` |

The calendars, the 16 checks, their expected statuses, the scoring rule and the time limits are the same. The script checks file digests, not Git history.

## Rules that still apply

A suite is still refused in full, with `invalid-tests` on every check, if it does any of the following:

- Imports anything except `collections`, `functools`, `itertools` or `math`, or uses a relative import.
- Defines a class, including `class Token(object)`.
- Uses an attribute starting with `_`, or the attributes `format` or `format_map`.
- Uses any name starting with `__`.
- Uses one of these names: `breakpoint`, `compile`, `delattr`, `dir`, `eval`, `exec`, `getattr`, `globals`, `hasattr`, `id`, `input`, `locals`, `open`, `setattr`, `super`, `type`, `vars`.
- Does not parse.

Only the reduced builtins are available, and `print` does nothing. A builtin outside that list raises `NameError`, which counts as `crashed`. A suite without a `test_*` function gets `no-tests`. All three correct calendars must accept a suite before any defect is credited. A defect counts only if a test raises `AssertionError` and no test raises another exception on that build.

## Run

These commands need no network access and make no model calls. The first **executes submitted code**, so use a disposable host. It takes no options and is not part of CI. Write its output outside the repository.

```sh
python3 -B scripts/booking_review.py > ../booking-review.json
python3 -B -m unittest discover -s tests -p test_booking_review.py -v
```

The script takes configurations from the [roster](../series/flight-01/roster.json) and reads each `evidence/<config>/r<1-3>/BB-016/` pair through the safe reader of [replay_flight.py](../scripts/replay_flight.py). It authenticates all pairs before executing any. Then, for each suite, it:

1. Runs the frozen judge with the checks in normal and reversed order.
2. Rebuilds the receipt and requires an exact match with the published one.
3. Runs the revised judge in both orders.

Every run uses the [offline sandbox](../docs/isolation.md). There is no unsandboxed mode or fallback. On success the exit status is 0 and stdout holds one JSON document. If the sandbox is unavailable, a pair is incomplete, a digest or receipt differs, or statuses depend on check order, the script exits 2 with a message on stderr and no JSON.

```text
{original_judge_sha256, revised_judge_sha256,
 rows: [{config, rep, solution_sha256,
         before: {passed, statuses}, after: {passed, statuses}}]}
```

`statuses` maps each check ID to the judge's status, sorted by ID. `passed` counts the checks with the expected status, out of 16. Rows follow roster order, then repetition. A run with no published suite has no row. It is not a zero.

The tests use authored suites and synthetic folders only. The reference suite plus an `object()` sentinel gets 0/16 from the frozen judge and 16/16 from the revised one. The near-miss suite plus the same sentinel only recovers the near-miss score. Tests that run the judge skip where no sandbox works, so check for skips.

## Read the results with care

- **The rule was chosen after seeing a rejection.** This is an exploratory sensitivity check, not a preregistered result.
- **The revision can only help.** It changes suites that use the name `object`, and those had 0 passed. An increase is not evidence of a general improvement. A suite without that name should have identical statuses before and after. Treat any difference there as an unstable run.
- **It does not measure what agents would have done under a clearer rule.** An agent may have avoided `object` because it guessed the restriction. The submissions are fixed, and there are at most three repetitions per configuration.
- **It does not decide whether the original rejection was fair.** It shows how much of a score depends on this one rule. Suites refused for another reason stay refused.
- **Timing can matter.** The judge has wall-clock limits, so a heavily loaded host can cause a `timeout`. The output is deterministic only when the suites and the host behave consistently.

## Known limits

- **The static rules are not a security boundary.** Python's class patterns can read underscore attributes without the syntax the judge looks for. The frozen judge already allows this through classes such as `Exception`. Allowing `object` widens it, because `case object(__class__=found)` matches any value, including a calendar. The study does not detect this. Before relying on a changed row, check that suite for `match` statements.
- **The revision allows the name, not only the call `object()`.** For example, `isinstance(x, object)` is also accepted.
- **The sandbox protects the host, not the verdict.** Its [limits](../docs/isolation.md#limits) apply here. The Linux backend has not been tested.
- **Isolation, storage and judge failures stop the whole study.** They are not reported as rows. That includes a published process-failure receipt, which this script does not support for BB-016.
