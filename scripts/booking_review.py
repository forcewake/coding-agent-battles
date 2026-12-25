"""Correction study for BB-016. This command executes submitted code in the offline sandbox.

It regrades the published Flight 01 test suites with the frozen judge and with one
revision that lets a suite use the builtin `object`. Nothing is written. Official
receipts and scores stay as they are. Scope and limits: tasks/booking-review.md.

Use a disposable host. There is no option to run without isolation:
python3 -B scripts/booking_review.py > /path/outside/the/repository/review.json
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import tempfile

if __package__:
    from . import replay_flight as replay
else:
    import replay_flight as replay

battle, isolate = replay.battle, replay.isolate
ROOT = replay.ROOT
KEY = "BB-016"
TASK = battle.TASKS[KEY]
ORIGINAL_SHA256 = "4f04575edafc950ef128dac47c67f6fc5da5a267bca49a9400727529403ae091"
REVISED_SHA256 = "2ba9e28c55fa88d1eaf6fd551e81ad1cf7a49d956f5b8b295fa520e68f44e505"
# The whole revision. Each old line must occur exactly once in the frozen judge.
CHANGES = (
    ('    "globals", "hasattr", "id", "input", "locals", "object", "open", "setattr", "super",\n',
     '    "globals", "hasattr", "id", "input", "locals", "open", "setattr", "super",\n'),
    ('    "isinstance iter len list map max min next range repr reversed round set sorted str "\n',
     '    "isinstance iter len list map max min next object range repr reversed round set sorted str "\n'),
)
STATUSES = {"accepted", "rejected", "crashed", "timeout", "no-tests", "invalid-tests",
            "controls-failed", "bad-input"}


def revise(original):
    battle.require(battle.sha(original) == ORIGINAL_SHA256, "frozen judge digest mismatch")
    text = original.decode()
    for old, new in CHANGES:
        battle.require(text.count(old) == 1, "judge replacement must match exactly once")
        text = text.replace(old, new)
    revised = text.encode()
    battle.require(battle.sha(revised) == REVISED_SHA256, "revised judge digest mismatch")
    return revised


@contextmanager
def judges():
    """Yield the frozen and revised exercises, staged from one verified read of the sources."""
    battle.frozen(TASK)
    original = battle.file_bytes(TASK.path / TASK.entry)
    files = battle.starter(TASK)
    with tempfile.TemporaryDirectory(prefix="booking-review-") as tmp:
        def stage(name, judge):
            folder = Path(tmp) / name
            (folder / "fixture").mkdir(parents=True)
            for file, body in files.items():
                (folder / ("" if file == "task.md" else "fixture") / file).write_bytes(body)
            (folder / TASK.entry).write_bytes(judge)

            class Staged(battle.Task):
                path = folder  # Only the source folder differs from the frozen task.

            return Staged(**vars(TASK))

        yield stage("before", original), stage("after", revise(original))


def measure(task, code, checks):
    """Judge statuses by check ID. Both input orders must agree on every one."""
    battle.require(battle.ISOLATED is True, "isolation is mandatory")
    seen = []
    for batch in (checks, checks[::-1]):
        values = battle.run(task, code, battle.encode([c["input"] for c in batch]))
        battle.require(isinstance(values, list) and len(values) == len(batch)
                       and all(isinstance(v, str) and v in STATUSES for v in values), "bad judge output")
        seen.append({c["id"]: v for c, v in zip(batch, values, strict=True)})
    battle.require(seen[0] == seen[1], "statuses depend on input order")
    return dict(sorted(seen[0].items()))


def score(statuses, checks):
    """The scoring rule of battle.grade, applied to known statuses."""
    failed = {c["id"] for c in checks if statuses[c["id"]] != c["expected"]}
    return {"verdict": "fail" if failed else "pass", "passed": len(checks) - len(failed),
            "total": len(checks), "failed": sorted(failed),
            "critical_failed": sorted(c["id"] for c in checks if c["critical"] and c["id"] in failed)}


def collect(flight):
    """Read and authenticate every published pair before any of them is executed."""
    digest = battle.sha(battle.encode(battle.identity(TASK)))
    found = []
    for config in replay.roster(flight):
        for rep in replay.REPETITIONS:
            for label, _, code, raw in replay.pairs(flight, [config], [rep], [KEY]):
                if code is None and raw is None:
                    continue
                battle.require(code is not None and raw is not None, f"{label} is not a complete pair")
                recorded = battle.decode(raw)
                known = {"pack": TASK.pack, "task": KEY, "task_sha256": digest,
                         "solution_sha256": battle.sha(code)}
                battle.require(isinstance(recorded, dict)
                               and all(recorded.get(k) == v for k, v in known.items()),
                               f"{label} identity mismatch")
                found.append((label, config, rep, code, known, recorded))
    battle.require(found, "no published pairs")
    return found


def review(flight):
    checks = battle.cases(TASK)
    rows = []
    with judges() as (frozen, revised):
        for label, config, rep, code, known, recorded in collect(flight):
            try:
                before = measure(frozen, code, checks)
                result = score(before, checks)
                battle.require(battle.encode({**known, **result}) == battle.encode(recorded),
                               "receipt mismatch")
                after = measure(revised, code, checks)
            except battle.Invalid as exc:
                raise battle.Invalid(f"{label} {exc}") from exc
            rows.append({"config": config, "rep": rep, "solution_sha256": known["solution_sha256"],
                         "before": {"passed": result["passed"], "statuses": before},
                         "after": {"passed": score(after, checks)["passed"], "statuses": after}})
    return {"original_judge_sha256": ORIGINAL_SHA256, "revised_judge_sha256": REVISED_SHA256,
            "rows": rows}


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args(args)
    previous = battle.ISOLATED
    battle.ISOLATED = True
    try:
        battle.require(os.name == "posix", "a supported POSIX sandbox is required")
        root = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            with replay.directory(root, "series") as series, \
                    replay.directory(series, "flight-01") as flight:
                report = review(flight)
        finally:
            os.close(root)
        print(json.dumps(report, indent=2))  # Only a complete study is ever printed.
        return 0
    except isolate.Unavailable:
        print("Offline isolation unavailable. Review stopped.", file=sys.stderr)
    except OSError:
        print("Unsafe path or I/O error. Review stopped.", file=sys.stderr)
    except (ValueError, KeyError) as exc:
        print(f"Cannot review: {exc}", file=sys.stderr)
    finally:
        battle.ISOLATED = previous
    return 2


if __name__ == "__main__":
    sys.exit(main())
