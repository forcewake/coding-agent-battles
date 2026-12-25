"""Regrade published Flight 01 solutions. This command executes code in the offline sandbox.

Use a disposable host and the trusted revision of the verifier. For example:
python3 -B scripts/replay_flight.py --config hy-high --repetition 1 --task BB-013

This verifies grade receipts only. Protocol decisions and agent identity are separate.
"""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

if __package__:
    from . import battle, isolate
    from .build_pilot import error_receipt
else:
    import battle
    import isolate
    from build_pilot import error_receipt

ROOT = Path(__file__).resolve().parents[1]
TASKS = tuple(f"BB-{n:03}" for n in range(13, 19))
REPETITIONS = (1, 2, 3)


@contextmanager
def directory(parent, name):
    """Descend one fixed or allowlisted component, without following links."""
    if parent is None:
        yield None
        return
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        yield None
        return
    try:
        yield fd
    finally:
        os.close(fd)


def read_file(folder, name):
    """Only materialize single-link, regular, bounded files from the evidence tree."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        battle.require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe evidence file")
        data = file.read(battle.MAX_BYTES + 1)
        battle.require(len(data) <= battle.MAX_BYTES, "oversized evidence file")
        return data


def roster(folder):
    battle.require(folder is not None, "missing flight directory")
    raw = read_file(folder, "roster.json")
    battle.require(raw, "missing roster")
    value = battle.decode(raw)
    battle.require(isinstance(value, dict) and isinstance(value.get("configs"), list), "bad roster")
    names = []
    for record in value["configs"]:
        key = record.get("id") if isinstance(record, dict) else None
        battle.require(isinstance(key, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", key)
                       and key not in names, "unsafe or duplicate roster entry")
        names.append(key)
    battle.require(names, "empty roster")
    return names


def pairs(flight, configs, repetitions, tasks):
    with directory(flight, "evidence") as evidence:
        for config in configs:
            with directory(evidence, config) as participant:
                for rep in repetitions:
                    with directory(participant, f"r{rep}") as run:
                        for key in tasks:
                            label = f"{config}/r{rep}/{key}"
                            with directory(run, key) as folder:
                                if folder is None:
                                    yield label, key, None, None
                                    continue
                                code = read_file(folder, battle.TASKS[key].editable)
                                receipt = read_file(folder, "receipt.json")
                                yield label, key, code, receipt


def reproduce(key, code, raw):
    battle.require(battle.ISOLATED, "isolation is mandatory")
    task = battle.TASKS[key]
    recorded = battle.decode(raw)
    # Verify both hashes before running even a single byte of the submission.
    battle.require(isinstance(recorded, dict) and recorded.get("task") == key
                   and recorded.get("pack") == task.pack
                   and recorded.get("task_sha256") == battle.sha(battle.encode(battle.identity(task)))
                   and recorded.get("solution_sha256") == battle.sha(code), "identity mismatch")
    with tempfile.TemporaryDirectory(prefix="flight-replay-") as tmp:
        workspace = Path(tmp) / "attempt"
        battle.prepare(task, workspace)
        (workspace / task.editable).write_bytes(code)
        try:
            actual = battle.receipt(task, workspace)
        except battle.Invalid as exc:
            if str(exc) != "process exited 1":
                raise
            actual = error_receipt(task, code)
    battle.require(battle.encode(actual) == battle.encode(recorded), "receipt mismatch")
    return actual["verdict"]


def run(flight, opts):
    approved = roster(flight)
    battle.require(opts.config is None or opts.config in approved, "configuration absent from roster")
    configs = [opts.config] if opts.config else approved
    reps = [opts.repetition] if opts.repetition else REPETITIONS
    tasks = [opts.task] if opts.task else TASKS
    for key in tasks:
        battle.frozen(battle.TASKS[key])
    matched = mismatches = skipped = 0
    for label, key, code, raw in pairs(flight, configs, reps, tasks):
        if raw is None:
            skipped += 1
            print("SKIP", label, "no receipt" if code is not None else "no published pair")
        elif code is None:
            mismatches += 1
            print("MISMATCH", label, "receipt without solution")
        else:
            try:
                verdict = reproduce(key, code, raw)
            except battle.Invalid as exc:
                mismatches += 1
                print("MISMATCH", label, exc)
            else:
                matched += 1
                print("MATCH", label, verdict)
    print(f"Matched {matched}, mismatches {mismatches}, skipped {skipped}.")
    battle.require(matched + mismatches, "no receipt pairs selected")
    return 1 if mismatches else 0


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="exact ID from the Flight 01 roster")
    parser.add_argument("--repetition", type=int, choices=REPETITIONS)
    parser.add_argument("--task", choices=TASKS)
    opts = parser.parse_args(args)
    previous = battle.ISOLATED
    battle.ISOLATED = True
    try:
        battle.require(os.name == "posix", "a supported POSIX sandbox is required")
        root = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            with directory(root, "series") as series, directory(series, "flight-01") as flight:
                return run(flight, opts)
        finally:
            os.close(root)
    except isolate.Unavailable:
        print("Offline isolation unavailable. Replay stopped.", file=sys.stderr)
    except OSError:
        print("Unsafe path or I/O error. Replay stopped.", file=sys.stderr)
    except (ValueError, KeyError) as exc:
        print(f"Cannot replay: {exc}", file=sys.stderr)
    finally:
        battle.ISOLATED = previous
    return 2


if __name__ == "__main__":
    sys.exit(main())
