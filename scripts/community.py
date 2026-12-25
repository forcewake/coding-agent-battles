"""Scaffold or lint an untrusted public result extract. Never execute submissions."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

if __package__:
    from .check_public_data import scan_text
else:
    from check_public_data import scan_text

ROOT = Path(__file__).resolve().parents[1]
INBOX = ROOT / "community" / "submissions"
PACKS = ("pack-01", "pack-02")
FORMAT = "cab-extract-1"
METRICS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens",
           "billed_usd", "estimated_usd")
CONFIG = ("agent", "version", "provider", "requested_model", "effort", "tools",
          "permissions", "budget", "other_settings")
INVALID = ("provider-outage", "login-failed", "harness-startup")
UNGRADED = ("timeout", "protected-file-change", "execution-error", "no-change")
DIGEST = r"[a-f0-9]{64}"
SLUG = r"[a-z0-9][a-z0-9-]{0,62}"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def label(value):
    # Short public labels only. No account IDs, paths, commands or external links.
    return matches(value, r"[a-zA-Z0-9][a-zA-Z0-9 .,+()_/-]{0,159}") and (
        ".." not in value and "//" not in value and " /" not in value)


def integer(value, low=0, high=2**53-1):
    return type(value) is int and low <= value <= high


def fields(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys), "unexpected or missing fields")


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def manifests(names):
    require(names and len(set(names)) == len(names), "choose each pack once")
    digests, tasks = {}, {}
    for name in names:
        require(name in PACKS, "unsupported pack")
        path = ROOT / "docs" / "pack" / (name + ".json")
        require(path.is_file() and not path.is_symlink(), "pack unavailable in this checkout")
        raw = path.read_bytes()
        manifest = json.loads(raw, object_pairs_hook=unique)
        require(manifest["id"] == name and manifest["tasks"], "wrong or empty manifest")
        digests[name] = hashlib.sha256(raw).hexdigest()
        for key, task in manifest["tasks"].items():
            require(key not in tasks, "duplicated task across packs")
            tasks[key] = (name, task)
    return digests, tasks


def blank(task, attempt):
    return dict(task=task, attempt=attempt, kind="planned", parent=None, change=None,
                outcome="pending", reason=None, start=None, end=None, reported_model=None,
                agent_exit=None, verifier_exit=None, agent_log_sha256=None,
                verifier_log_sha256=None, receipt=None,
                telemetry={k: dict(status="unavailable", value=None, source=None) for k in METRICS})


def draft(series, config, packs, repeats):
    require(matches(series, SLUG) and matches(config, SLUG), "expected lowercase slugs")
    require(integer(repeats, 1, 100), "repeats must be 1..100")
    digests, tasks = manifests(packs)
    return dict(format=FORMAT, series=series, config=config, plan_commit=None,
                settings=dict.fromkeys(CONFIG), pack_sha256=digests, repeats=repeats,
                timebox_seconds=None, concurrency=None, invalid_reasons=[],
                attempts=[blank(task, n) for n in range(1, repeats + 1) for task in tasks])


def check_receipt(r, key, pack, task, outcome):
    fields(r, ("pack", "task", "task_sha256", "solution_sha256", "failed", "critical_failed",
               "verdict", "total", "passed"))
    require(r["task"] == key and r["pack"] == pack and r["task_sha256"] == task["task_sha256"]
            and matches(r["solution_sha256"], DIGEST), "wrong receipt identity")
    checks = {c["id"]: c["critical"] for c in task["checks"]}
    missed = r["failed"]
    require(isinstance(missed, list) and all(isinstance(k, str) and k in checks for k in missed)
            and missed == sorted(set(missed)), "bad failure list")
    require(r["critical_failed"] == [k for k in missed if checks[k]], "wrong critical misses")
    require(integer(r["total"]) and integer(r["passed"]) and r["total"] == len(checks)
            and r["passed"] == len(checks) - len(missed)
            and r["verdict"] == outcome == ("fail" if missed else "pass"), "wrong verdict or total")


def check_telemetry(data):
    fields(data, METRICS)
    for name, item in data.items():
        fields(item, ("status", "value", "source"))
        value, source, status = item["value"], item["source"], item["status"]
        if status == "unavailable":
            require(value is None and source is None, "unavailable metric must have null value and source")
            continue
        require(label(source), "missing metric source")
        if name.endswith("_tokens"):
            require(integer(value), "token count must be a nonnegative integer")
        else:
            require(matches(value, r"(0|[1-9][0-9]{0,11})(\.[0-9]{1,12})?"), "expected decimal USD string")
        allowed = ("estimated",) if name == "estimated_usd" else ("measured", "not-comparable")
        require(status in allowed, "incorrect metric status")


def instant(value):
    require(matches(value, r"\d{4}-\d\d-\d\dT\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z"), "expected UTC timestamp")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("invalid timestamp") from None


def check_run(row, plan, task):
    key, outcome, reason = row["task"], row["outcome"], row["reason"]
    if outcome == "missing":
        missing = blank(key, row["attempt"])
        missing.update(outcome="missing", reason=reason)
        require(row == missing and label(reason), "missing slot needs reason and no run data")
        return
    elapsed = (instant(row["end"]) - instant(row["start"])).total_seconds()
    require(elapsed >= 0, "negative duration")
    require(outcome != "pass" or elapsed <= plan["timebox_seconds"], "pass after timebox")
    require(row["reported_model"] is None or label(row["reported_model"]), "invalid reported model")
    require(row["agent_exit"] is None or integer(row["agent_exit"], -255, 255), "bad agent exit")
    verify = row["verifier_exit"]
    require(verify is None or integer(verify, 0, 2), "bad verifier exit")
    require(matches(row["agent_log_sha256"], DIGEST), "missing agent or launcher log digest")
    require(row["verifier_log_sha256"] is None if verify is None else
            matches(row["verifier_log_sha256"], DIGEST), "wrong verifier log digest")
    check_telemetry(row["telemetry"])
    if outcome == "invalid":
        require(reason in plan["invalid_reasons"] and verify is None and row["receipt"] is None,
                "invalid attempt needs a declared infrastructure cause and no grade")
    elif row["receipt"] is None:
        require(outcome == "fail" and reason in UNGRADED and verify in (None, 2),
                "ungraded failure needs a failure category")
    else:
        require((outcome == "pass" and verify == 0 and reason is None) or
                (outcome == "fail" and verify == 1 and reason in ("no-change", "wrong-change")),
                "grade disagrees with outcome, exit code or reason")
        check_receipt(row["receipt"], key, *task, outcome)


def validate(data):
    fields(data, ("format", "series", "config", "plan_commit", "settings", "pack_sha256",
                  "repeats", "timebox_seconds", "concurrency", "invalid_reasons", "attempts"))
    require(data["format"] == FORMAT and matches(data["series"], SLUG)
            and matches(data["config"], SLUG), "bad format, series or config")
    require(not scan_text(json.dumps(data, ensure_ascii=False, allow_nan=False)),
            "possible private data, remove it before submission")
    require(matches(data["plan_commit"], r"[a-f0-9]{40}"), "expected a plan commit")
    fields(data["settings"], CONFIG)
    require(all(label(value) for value in data["settings"].values()), "invalid configuration label")
    require(integer(data["timebox_seconds"], 1) and integer(data["concurrency"], 1), "missing limits")
    reasons = data["invalid_reasons"]
    require(isinstance(reasons, list) and all(r in INVALID for r in reasons)
            and len(set(reasons)) == len(reasons), "bad invalid reasons")
    require(isinstance(data["pack_sha256"], dict), "expected pack digests")
    digests, tasks = manifests(data["pack_sha256"])
    require(digests == data["pack_sha256"], "manifest changed")
    n, rows = data["repeats"], data["attempts"]
    require(integer(n, 1, 100) and isinstance(rows, list), "bad repeat count or attempts")
    counts = {key: 0 for key in tasks}
    history, replaced = {}, set()
    for i, row in enumerate(rows, 1):
        try:
            fields(row, blank("", 1))
            key, attempt, parent = row["task"], row["attempt"], row["parent"]
            require(isinstance(key, str) and key in tasks and integer(attempt, 1)
                    and attempt == counts[key] + 1, "unknown task, duplicate or out of order")
            if attempt <= n:
                require(row["kind"] == "planned" and parent is None and row["change"] is None,
                        "planned attempt cannot be a repair or replacement")
            else:
                require(integer(parent, 1, attempt-1), "bad parent attempt")
                prior = history[key, parent]
                if row["kind"] == "replacement":
                    require(prior == "invalid" and (key, parent) not in replaced
                            and row["change"] is None, "only one replacement per invalid attempt")
                    replaced.add((key, parent))
                else:
                    require(row["kind"] == "repair" and prior in ("fail", "pass")
                            and label(row["change"]), "repair needs an original and a change")
            check_run(row, data, tasks[key])
            history[key, attempt] = row["outcome"]
            counts[key] += 1
        except ValueError as exc:
            raise ValueError(f"attempt row {i}: {exc}") from None
    require(min(counts.values()) >= n, "incomplete task matrix, mark missing runs explicitly")


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4_000_000,
            "expected regular JSON file up to 4 MB")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("expected UTF-8 JSON") from None


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("path", type=Path)
    init.add_argument("--series", required=True)
    init.add_argument("--config", required=True)
    init.add_argument("--pack", choices=PACKS, action="append")
    init.add_argument("--repeats", type=int, default=3)
    check = sub.add_parser("validate")
    check.add_argument("paths", type=Path, nargs="*")
    opts = parser.parse_args(args)
    try:
        if opts.action == "init":
            data = draft(opts.series, opts.config, opts.pack or ["pack-01"], opts.repeats)
            with opts.path.open("x", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
                file.write("\n")
            print("Created an incomplete draft. Fill all slots and run validate.")
        else:
            require(not INBOX.is_symlink(), "submission directory cannot be a symlink")
            paths = opts.paths or (sorted(INBOX.iterdir()) if INBOX.exists() else [])
            seen, plans = set(), {}
            for i, path in enumerate(paths, 1):
                try:
                    data = read(path)
                    validate(data)
                    key = (data["series"], data["config"])
                    require(key not in seen, "duplicate series/config")
                    seen.add(key)
                    plan = tuple(data[k] for k in ("plan_commit", "pack_sha256", "repeats",
                                                  "timebox_seconds", "concurrency", "invalid_reasons"))
                    require(plans.setdefault(data["series"], plan) == plan, "inconsistent series plan")
                    if not opts.paths:
                        require(path.name == "--".join(key) + ".json", "wrong submission filename")
                except ValueError as exc:
                    raise ValueError(f"file {i}: {exc}") from None
            print(f"Checked {len(paths)} contributor extracts. No submitted code executed. Provenance requires review.")
    except (ValueError, RecursionError, OSError) as exc:
        # Filesystem and parser errors can contain private paths or untrusted values.
        print(str(exc) if type(exc) is ValueError else "Cannot read or create extract", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
