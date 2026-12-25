"""Reproduce an individual BB-022 job outside the scored batch. Never used in CI."""
import argparse
import sys
import time

if __package__:
    from . import battle, build_hard as report, hard
else:
    import battle
    import build_hard as report
    import hard


def source(config, rep):
    key = "BB-022"
    task = hard.TASKS[key]
    battle.frozen(task)
    roster = report.pilot.load(report.SERIES / "design.json")["configs"]
    battle.require(config in [c["id"] for c in roster] and rep in report.REPS, "unknown run")
    folder = report.SERIES / "evidence" / config / f"r{rep}" / key
    code = battle.file_bytes(folder / task.editable)
    report.validate(report.pilot.load(folder / "receipt.json"), key,
                    report.pilot.load(hard.PACK)["tasks"][key], code)
    return code


def probe(code, case):
    battle.require(battle.ISOLATED, "isolation is required")
    start = time.monotonic()
    try:
        actual = battle.run(hard.TASKS["BB-022"], code, battle.encode([case["input"]]))
        result = "match" if battle.encode(actual) == battle.encode([case["expected"]]) else "mismatch"
    except battle.Invalid as exc:
        result = str(exc)
    return result, round(time.monotonic() - start, 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config")
    parser.add_argument("run", type=int, choices=report.REPS)
    cases = {c["id"]: c for c in battle.cases(hard.TASKS["BB-022"])}
    parser.add_argument("job", choices=cases)
    args = parser.parse_args()
    battle.ISOLATED = True
    code = source(args.config, args.run)
    result, elapsed = probe(code, cases[args.job])
    print(args.config, args.run, args.job, result, elapsed, "seconds")
    return int(result != "match")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(f"Cannot run isolated probe: {exc}")
