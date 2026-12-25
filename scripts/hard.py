"""Pack 03. Execute only after review on a disposable host. Grading always requires OS isolation."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

if __package__:
    from . import battle
else:
    import battle


class Exercise(battle.Task):
    pack = "pack-03"


TASKS = {t.slug[:6]: t for t in (
    Exercise("BB-019-settlement", "Marketplace settlement", "Python", "solve.py", "solve.py",
             "Reconcile revised captures and partial refunds across exchange rates."),
    Exercise("BB-020-editor", "Offline editor reconciliation", "Node.js", "solve.mjs", "solve.mjs",
             "Rebase pending edits across delayed revisions and preserve undo history."),
    Exercise("BB-021-billing", "Cloud billing", "SQLite", "run.py", "report.sql",
             "Allocate capped charges and apply expiring credits to corrected usage."),
    Exercise("BB-022-resolver", "Dependency resolution", "Python", "solve.py", "solve.py",
             "Find a globally optimal installation or explain the conflict."),
    Exercise("BB-023-sync", "Offline synchronization", "Node.js", "solve.mjs", "solve.mjs",
             "Reconcile local work and delayed server responses."),
    Exercise("BB-024-field-service", "Field dispatch", "Python", "solve.py", "solve.py",
             "Plan crew routes and identify jobs guaranteed under competing objectives."),
)}
PACK = battle.PACK / "pack-03.json"
ERRORS = ("process timed out", "wrong result shape", "oversized output", "invalid JSON")


def self_test(record=False):
    """Only runs repository-authored controls. Does not read agent evidence."""
    pack = {"id": "pack-03", "tasks": {key: battle.controls(t) for key, t in TASKS.items()}}
    for key, item in pack["tasks"].items():
        print(key, len(item["checks"]), "checks", *(f"{k} {v['passed']}" for k, v in item["controls"].items()))
    raw = json.dumps(pack, indent=2) + "\n"
    if record:
        PACK.write_text(raw)
    else:
        battle.require(PACK.read_bytes() == raw.encode(), "Pack 03 controls drifted")


def receipt(task, workspace):
    """Only a successful batch in both orders can have a check count."""
    battle.require(battle.ISOLATED, "offline isolation is required")
    battle.frozen(task)
    code = battle.submission(task, workspace)
    try:
        outcome = battle.grade(task, code)
    except battle.Invalid as exc:
        reason = str(exc)
        if reason not in ERRORS and not reason.startswith("process exited "):
            raise
        outcome = dict(verdict="fail", passed=None, failed=[], critical_failed=[],
                       total=len(battle.cases(task)), error=reason)
    return dict(pack=task.pack, task=task.slug[:6], solution_sha256=battle.sha(code),
                task_sha256=battle.sha(battle.encode(battle.identity(task))), **outcome)


def reproduce(task, code, recorded):
    battle.require(recorded.get("solution_sha256") == battle.sha(code) and
                   recorded.get("task_sha256") == battle.sha(battle.encode(battle.identity(task))),
                   "evidence digests differ")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "attempt"
        battle.prepare(task, path)
        (path / task.editable).write_bytes(code)
        current = receipt(task, path)
    battle.require(battle.encode(current) == battle.encode(recorded), "receipt mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("self-test").add_argument("--record", action="store_true")
    for action in ("prepare", "grade", "replay"):
        sub = commands.add_parser(action)
        sub.add_argument("task", choices=TASKS)
        sub.add_argument("path", type=Path)
    args = parser.parse_args()
    battle.ISOLATED = True
    try:
        if args.action == "self-test":
            self_test(args.record)
            return 0
        task = TASKS[args.task]
        battle.frozen(task)
        if args.action == "prepare":
            battle.prepare(task, args.path)
        elif args.action == "grade":
            result = receipt(task, args.path)
            print(json.dumps(result, indent=2))
            return int(result["verdict"] != "pass")
        else:
            code = battle.file_bytes(args.path / task.editable)
            recorded = battle.decode(battle.file_bytes(args.path / "receipt.json"))
            reproduce(task, code, recorded)
            print("Matched", args.task, recorded["verdict"])
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Cannot {args.action}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
