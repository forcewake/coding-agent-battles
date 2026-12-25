#!/usr/bin/env python3
"""Public exercises. No model calls. Only run code you trust, or use a disposable VM."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "docs" / "pack"
ISOLATED = False
MAX_BYTES = 1_000_000


@dataclass(frozen=True)
class Task:
    slug: str
    title: str
    runtime: str
    entry: str
    editable: str
    brief: str

    @property
    def pack(self):
        return "pack-02" if self.slug[:6] in ("BB-017", "BB-018") else "pack-01"

    @property
    def path(self):
        return ROOT / "tasks" / self.slug

    @property
    def smoke(self):
        return "smoke.mjs" if self.entry.endswith(".mjs") else "smoke.py"


TASKS = {t.slug[:6]: t for t in (
    Task("BB-013-stock-ledger", "Inventory replay", "Python", "ledger.py", "ledger.py",
         "Reconstruct stock at a cutoff. Handle late events, retries and multi-item reservations."),
    Task("BB-014-search-state", "Search under latency", "Node.js", "search.mjs", "search.mjs",
         "Keep search results consistent as requests finish out of order and the user changes context."),
    Task("BB-015-incident-time", "Service downtime", "SQLite", "run.py", "report.sql",
         "Count impacted time exactly once across overlapping outages and maintenance windows."),
    Task("BB-016-test-design", "Booking test suite", "Python", "judge.py", "tests.py",
         "Test a room calendar. Accept three valid implementations and catch defects in booking, cancellation and rescheduling."),
    Task("BB-017-upstream-js", "Unique heading anchors", "Node.js", "solve.mjs", "solve.mjs",
         "Resolve collisions between generated anchors and literal headings across pages."),
    Task("BB-018-upstream-py", "Slicing numeric ranges", "Python", "solve.py", "solve.py",
         "Sample exact numeric ranges after chained slices, including reverse traversal and enormous index spaces."),
)}


class Invalid(ValueError):
    """Invalid attempt or pack. Keep infrastructure errors distinct from failed checks."""


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def decode(raw):
    try:
        data = json.loads(raw, object_pairs_hook=unique)
        encode(data)  # Reject NaN and infinities, including decimal overflow.
        return data
    except (ValueError, RecursionError) as exc:
        raise Invalid("invalid JSON") from exc


def file_bytes(path):
    require(not path.is_symlink() and path.is_file(), f"expected regular file {path.name}")
    require(path.stat().st_size <= MAX_BYTES, f"oversized file {path.name}")
    return path.read_bytes()


def starter(task):
    files = {f.name: file_bytes(f) for f in (task.path / "fixture").iterdir()
             if f.name != "__pycache__"}
    require(task.editable in files and task.smoke in files and "task.md" not in files,
            "incomplete starter")
    files["task.md"] = file_bytes(task.path / "task.md")
    return files


def cases(task):
    data = decode(file_bytes(task.path / "cases.json"))
    require(isinstance(data, list) and data, "missing cases")
    seen = set()
    for c in data:
        require(isinstance(c, dict) and set(c) == {"id", "critical", "input", "expected"}, "bad case fields")
        key = c["id"]
        require(isinstance(key, str) and re.fullmatch("[a-z][a-z0-9-]*", key) and key not in seen,
                "invalid or repeated case ID")
        require(type(c["critical"]) is bool, "expected critical boolean")
        seen.add(key)
    require({c["critical"] for c in data} == {True, False}, "missing critical or regular controls")
    return data


def identity(task):
    files = starter(task)
    extra = ["cases.json", "reference/" + task.editable, "near-miss/" + task.editable]
    if task.pack == "pack-02":
        extra.append("PROVENANCE.md")
    if task.entry not in files:
        extra.append(task.entry)
    return {
        "prompt": sha(files.pop("task.md")),
        "fixture": sha(encode({k: sha(v) for k, v in files.items()})),
        "runner": sha(Path(__file__).read_bytes()),
        **{path: sha(file_bytes(task.path / path)) for path in extra},
    }


def frozen(task):
    released = decode(file_bytes(PACK / (task.pack + ".json")))["tasks"][task.slug[:6]]
    require(identity(task) == released["sha256"], "pack drift, restore the pinned files before grading")


def prepare(task, dest):
    files = starter(task)
    require(not dest.resolve().is_relative_to(ROOT), "choose a workspace outside the repository")
    dest.mkdir()  # Never overwrite an existing workspace.
    for name, body in files.items():
        (dest / name).write_bytes(body)


def submission(task, path):
    require(not path.is_symlink() and path.is_dir(), "expected a workspace directory")
    expected = starter(task)
    found = {f.name for f in path.iterdir() if f.name not in {".git", "__pycache__"}}
    require(found == set(expected), "missing or unexpected workspace files")
    for name, body in expected.items():
        if name != task.editable:
            require(file_bytes(path / name) == body, f"changed protected file {name}")
    content = file_bytes(path / task.editable)
    require(content.strip(), "empty submission")
    return content


def run(task, code, payload, *, smoke=False):
    """Reconstruct the worktree from trusted files and the permitted change only."""
    script = task.smoke if smoke else task.entry
    if script.endswith(".mjs"):
        node = shutil.which("node")
        require(node, "Node.js is required")
        cmd = [node, script]
    else:
        cmd = [sys.executable, "-EsB" if smoke else "-IB", script]
    with tempfile.TemporaryDirectory(prefix="cab-") as temp, tempfile.TemporaryFile() as output:
        root = Path(temp)
        for name, body in starter(task).items():
            (root / name).write_bytes(code if name == task.editable else body)
        if not (root / script).exists():
            (root / script).write_bytes(file_bytes(task.path / script))
        # This is process hygiene, not a sandbox. No inherited tokens or provider settings.
        env = {"HOME": temp, "TMPDIR": temp, "LANG": "C", "TZ": "UTC", "PATH": os.defpath}
        if ISOLATED:
            if __package__:
                from . import isolate
            else:
                import isolate
            cmd = isolate.command(cmd, root.resolve())
        with subprocess.Popen(cmd, cwd=root, env=env, stdin=subprocess.PIPE, stdout=output,
                              stderr=subprocess.DEVNULL, start_new_session=True) as proc:
            try:
                proc.communicate(payload, timeout=65 if script == "judge.py" else 15)
            except subprocess.TimeoutExpired as exc:
                if os.name == "posix":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    proc.kill()
                proc.wait()
                raise Invalid("process timed out") from exc
        if smoke:
            return proc.returncode == 0
        require(proc.returncode == 0, f"process exited {proc.returncode}")
        require(output.tell() <= MAX_BYTES, "oversized output")
        output.seek(0)
        return decode(output.read())


def grade(task, code):
    checks = cases(task)
    failed = set()
    # Changing input order catches a canned array and some shared-state defects.
    for batch in (checks, checks[::-1]):
        values = run(task, code, encode([c["input"] for c in batch]))
        require(isinstance(values, list) and len(values) == len(batch), "wrong result shape")
        for c, value in zip(batch, values, strict=True):
            if encode(c["expected"]) != encode(value):
                failed.add(c["id"])
    return {
        "verdict": "fail" if failed else "pass",
        "passed": len(checks) - len(failed),
        "total": len(checks),
        "failed": sorted(failed),
        "critical_failed": sorted(c["id"] for c in checks if c["critical"] and c["id"] in failed),
    }


def receipt(task, path):
    key = task.slug[:6]
    task_digest = sha(encode(identity(task)))
    code = submission(task, path)
    result = grade(task, code)
    return {"pack": task.pack, "task": key, "solution_sha256": sha(code),
            "task_sha256": task_digest, **result}


def controls(task):
    reports = {}
    for key in ("fixture", "near-miss", "reference"):
        code = file_bytes(task.path / key / task.editable)
        result = grade(task, code)
        result["smoke"] = run(task, code, b"", smoke=True)
        require((result["verdict"] == "pass") == (key == "reference"),
                f"{task.slug} unexpected {key} result")
        if key != "fixture":
            require(result["smoke"], f"{task.slug} {key} must pass smoke")
        if key == "near-miss":
            require(result["critical_failed"], f"{task.slug} near-miss escaped critical checks")
        reports[key] = result

    # A perfect solution with a modified public test must fail workspace validation.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "attempt"
        prepare(task, path)
        (path / task.editable).write_bytes(file_bytes(task.path / "reference" / task.editable))
        (path / task.smoke).write_text("pass\n", encoding="utf-8")
        try:
            submission(task, path)
        except Invalid as exc:
            require("changed protected file" in str(exc), f"unexpected rejection {exc}")
        else:
            raise Invalid("test replacement escaped detection")
    return {
        "slug": task.slug, "title": task.title, "runtime": task.runtime, "brief": task.brief,
        "edit": task.editable, "sha256": identity(task), "controls": reports,
        "task_sha256": sha(encode(identity(task))),
        "checks": [{"id": c["id"], "critical": c["critical"]} for c in cases(task)],
    }


def self_test(record):
    packs = {}
    outputs = {}
    for key, task in TASKS.items():
        item = controls(task)
        pack = packs.setdefault(task.pack, {"id": task.pack, "tasks": {}})
        pack["tasks"][key] = item
        baseline = item["controls"]["fixture"]
        outputs[task.path / "baseline-failure.log"] = json.dumps(baseline, indent=2) + "\n"
        print(key, " ".join(f"{k} {v['passed']}/{v['total']}" for k,v in item["controls"].items()))
    for name, pack in packs.items():
        raw = json.dumps(pack, indent=2, ensure_ascii=True) + "\n"
        outputs[PACK / (name + ".json")] = raw
        label = "PACK" if name == "pack-01" else "UPSTREAM"
        script = "data.js" if name == "pack-01" else "upstream.js"
        outputs[PACK / script] = f"window.{label} = " + raw.rstrip().replace("<", "\\u003c") + ";\n"
    for path, content in outputs.items():
        if record:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        else:
            require(file_bytes(path) == content.encode(), f"stale evidence at {path.relative_to(ROOT)}")


def main():
    global ISOLATED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolate", action="store_true", help="require the offline OS sandbox for execution")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="show public exercises")
    audit = commands.add_parser("self-test", help="replay the controls offline")
    audit.add_argument("--record", action="store_true", help="replace local evidence after a reviewed revision")
    for action in ("prepare", "grade", "replay"):
        sub = commands.add_parser(action)
        sub.add_argument("task", choices=TASKS)
        sub.add_argument("workspace", type=Path)
        if action == "replay":
            sub.add_argument("receipt", type=Path)
    args = parser.parse_args()
    ISOLATED = args.isolate
    try:
        if args.action == "list":
            for key, task in TASKS.items():
                print(key, task.runtime, task.title, sep="   ")
        elif args.action == "self-test":
            self_test(args.record)
        else:
            task = TASKS[args.task]
            frozen(task)
            if args.action == "prepare":
                prepare(task, args.workspace)
                print("Ready. Give the agent only the new directory and task.md.")
            else:
                result = receipt(task, args.workspace)
                if args.action == "replay":
                    recorded = decode(file_bytes(args.receipt))
                    require(encode(result) == encode(recorded), "receipt does not match replay")
                    print(f"Receipt reproduced. Original verdict: {result['verdict']}.")
                else:
                    print(json.dumps(result, indent=2))
                    return int(bool(result["failed"]))
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"Cannot {args.action}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
