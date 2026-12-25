# BB-016.1 · Booking test suite with explicit rules

This is a separate revision of [BB-016](BB-016-test-design/task.md) for future fresh runs. It does not change Pack 01, the frozen judge, published receipts or historical scores. Do not regrade old submissions with it, and do not mix its scores with BB-016.

No pilot participant ran this revision. The [correction study](booking-review.md) and its CSV field `review_passed` change only the `object` rule on old submissions. BB-016.1 applies additional restrictions, so its grades belong in their own series.

## What changed

- The brief lists every static rule, allowed import, refused name and available builtin.
- `object()` is allowed, so a suite can use it as an unknown booking ID.
- Class patterns in `match` statements are refused, because they can read private attributes. Other patterns still work.
- The checker rejects private and wildcard imports, access to `sys` and common Python frame attributes. The generated brief lists each restricted name.
- The smoke run checks the static rules before it runs any test, then uses the same reduced builtins as the judge.

The contract, the calendars, the 16 checks and the scoring rule are the same.

## Run

Run these commands from the repository root on macOS or Linux with Python 3.11 or later. Keep the workspace and receipt outside the repository.

```sh
python3 -B scripts/booking_v2.py prepare ../booking-run
python3 -B scripts/booking_v2.py smoke ../booking-run
python3 -B scripts/booking_v2.py grade ../booking-run > ../booking-receipt.json
python3 -B scripts/booking_v2.py replay ../booking-run ../booking-receipt.json
```

`prepare` creates a new directory with `task.md`, `booking.py`, `smoke.py` and `tests.py`. Give the agent only that directory. It edits only `tests.py`. The workspace command `python3 -B smoke.py` has no built-in sandbox. Use the runner above for isolation, or confine the entire agent workspace on a disposable host.

Grading allows five seconds per build and thirty per batch, including startup. The runner limits its smoke command to fifteen seconds. Running the workspace script directly has no timeout.

The other three commands execute the submitted code, always in the [offline sandbox](../docs/isolation.md). If the sandbox is unavailable they stop. There is no option to run without it.

| Exit status | Meaning |
|---|---|
| 0 | The smoke run passed, every check passed, or the receipt was reproduced |
| 1 | The smoke run or at least one check failed |
| 2 | Nothing was scored because of drift, an unsafe path, a receipt mismatch or an unavailable sandbox |

## Identity

[booking_v2.py](../scripts/booking_v2.py) builds the revision in memory from the frozen files. One pinned digest covers the frozen task and runner, the new judge, the brief and the smoke script. Any difference stops every command.

A receipt names the task `BB-016.1` and records that digest, the digests of the grading scripts and the submission, the score, and the status of each check. Receipts include the Python major and minor version and OS family. Exact replay requires the same Python minor version, OS family and digests for `booking_v2.py`, `booking_review.py`, `isolate.py` and `replay_flight.py`. For another runtime, use `grade` to create a separate receipt. Keep the repository commit with each receipt.

Symbolic links, hard links, extra files and changed protected files are refused. The folders `.git` and `__pycache__` are ignored.

## Limits

- **The static rules are not a security boundary.** They stop common shortcuts. Python internals can still be reached through some public attributes, so read a suite before relying on its score. The sandbox protects the host, not the verdict.
- **The judge is public.** It is absent from the workspace, but an agent with access to this repository or the web could find it, along with the reference suite. The operator has to prevent that.
- **Smoke is weak on purpose.** It covers the rules and one correct calendar. It says nothing about the defects or the other two correct calendars.
- **Results depend on the host.** The judge has wall-clock limits, and Python versions differ in the syntax they accept. Use the same Python minor version for the agent, grading and replay.
- **Memory and process count are not limited.** Use a disposable host.
- **The Linux sandbox has not been tested with this revision.**

## Tests

```sh
python3 -B -m unittest discover -s tests -p test_booking_v2.py -v
```

The tests use authored suites only. Those that need the sandbox are skipped, with the reason, where it does not work. Check the skip count before claiming verification on a particular platform.
