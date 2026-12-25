"""Generate the Flight 01 viewer from data only. No submitted program is run."""
import argparse
import csv
import io
from datetime import datetime
import json
import math
from pathlib import Path
import sys

if __package__:
    from . import battle, community
    from .check_public_data import scan_text
else:
    import battle
    import community
    from check_public_data import scan_text

ROOT = Path(__file__).resolve().parents[1]
TASKS = tuple(f"BB-{n:03}" for n in range(13, 19))
REPS = (1, 2, 3)
STATUSES = ("complete", "partial", "infrastructure", "protocol", "timeout", "missing")
CONFIG_FIELDS = ("id", "name", "harness", "provider", "model", "options")
ATTEMPT_FIELDS = ("config", "rep", "status", "elapsed_s", "reported", "reason",
                  "report_source", "unsubmitted", "unreached", "smoke_attempts",
                  "started_utc", "flags", "activity", "node_startup_error")
require = community.require


def directory(path, expected=None):
    require(not path.is_symlink() and path.is_dir(), "missing or linked directory")
    if expected is not None:
        require({p.name for p in path.iterdir()} == set(expected), "missing or unexpected entries")


def load(path):
    data = battle.decode(battle.file_bytes(path))
    require(isinstance(data, dict), "expected a JSON object")
    return data


def label(value):
    return isinstance(value, str) and 0 < len(value) <= 500 and value.isprintable() and value.strip()


def validate_plan(design, roster):
    community.fields(design, ("id", "primary", "repetitions", "orders", "configs"))
    community.fields(roster, ("revision", "task_commit", "configs"))
    require(design["id"] == "flight-01" and type(design["repetitions"]) is int
            and design["repetitions"] == len(REPS), "unexpected design")
    ids = [str(n) for n in range(13, 19)]
    require(design["orders"] == [ids[i:] + ids[:i] for i in (0, 2, 4)], "unexpected order")
    require(community.matches(roster["task_commit"], r"[a-f0-9]{40}")
            and community.integer(roster["revision"], 1), "bad roster revision")
    originals = design["configs"]
    require(isinstance(originals, list) and originals and isinstance(roster["configs"], list),
            "missing configurations")
    names, slots = set(), set()
    for entry in roster["configs"]:
        community.fields(entry, (*CONFIG_FIELDS, "slot"))
        key, slot = entry["id"], entry["slot"]
        require(community.matches(key, community.SLUG) and key not in names
                and community.integer(slot, 1) and slot not in slots, "bad roster ID or slot")
        require(all(label(entry[k]) for k in ("name", "harness", "provider", "model"))
                and isinstance(entry["options"], dict)
                and all(label(k) and (label(v) or type(v) is bool) for k, v in entry["options"].items()),
                "bad configuration fields")
        if slot <= len(originals):
            require({k: entry[k] for k in CONFIG_FIELDS} == originals[slot - 1], "original slot changed")
        names.add(key)
        slots.add(slot)
    pair = design["primary"]
    require(isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]
            and all(isinstance(k, str) and k in names for k in pair), "invalid primary pair")
    return names


def utc_minute(value):
    require(isinstance(value, str) and datetime.strptime(value, "%Y-%m-%dT%H:%MZ").strftime(
        "%Y-%m-%dT%H:%MZ") == value, "bad UTC minute")


def withdrawals(series, design, roster):
    removed = set(range(1, len(design["configs"]) + 1)) - {c["slot"] for c in roster["configs"]}
    data = load(series / "withdrawn.json")
    community.fields(data, ("routes",))
    routes = data["routes"]
    require(isinstance(routes, list), "bad withdrawn list")
    for route in routes:
        community.fields(route, ("slot", "status", "reason", "dispatches"))
        require(type(route["slot"]) is int and route["slot"] in removed and route["status"] == "withdrawn"
                and route["reason"] in ("authentication", "harness-startup"), "invalid withdrawal")
        removed.remove(route["slot"])
        events = route["dispatches"]
        require(isinstance(events, list) and 1 <= len(events) <= len(REPS), "missing startup history")
        for rep, event in enumerate(events, 1):
            community.fields(event, ("rep", "status", "requested_utc"))
            require(type(event["rep"]) is int and event["rep"] == rep
                    and event["status"] == "infrastructure", "invalid startup attempt")
            utc_minute(event["requested_utc"])
    require(not removed, "unaccounted original route")
    return routes


def check_attempt(a, config, rep, tasks=TASKS, extra_flags=(), *, extra_statuses=()):
    community.fields(a, ATTEMPT_FIELDS)
    require(a["config"] == config and type(a["rep"]) is int and a["rep"] == rep, "wrong attempt ID")
    require(a["status"] in (*STATUSES, *extra_statuses) and community.integer(a["smoke_attempts"]),
            "bad status or smoke count")
    if a["started_utc"] is not None:
        utc_minute(a["started_utc"])
    else:
        require(a["status"] in ("missing", "infrastructure"), "missing start")
    require(type(a["node_startup_error"]) is bool, "bad smoke observation")
    require((a["reported"] is None) == (a["report_source"] is None), "missing model provenance")
    for field, allowed in (("activity", ("t3", "launcher", "opencode")),
                           ("flags", ("directory-listing", "launcher-read", "edit-attempt", "direct-edit",
                                      "shell-output", "output-filter", "outside-access", "order", "direct-read", *extra_flags))):
        values = a[field]
        require(isinstance(values, list) and all(v in allowed for v in values)
                and len(values) == len(set(values)), "bad activity classification")
    require((a["status"] == "protocol") == bool(a["flags"]), "mismatched protocol flag")
    require(not a["flags"] or a["reason"], "missing flag explanation")
    elapsed = a["elapsed_s"]
    require(elapsed is None or type(elapsed) in (float, int) and 0 <= elapsed <= 2**53-1
            and math.isfinite(elapsed), "invalid elapsed time")
    require(all(a[k] is None or label(a[k]) for k in ("reported", "reason"))
            and a["report_source"] in (None, "opencode", "t3"), "bad session details")
    for field in ("unsubmitted", "unreached"):
        items = a[field]
        require(isinstance(items, list) and all(t in tasks for t in items)
                and len(set(items)) == len(items), "invalid task list")
    missing = set(a["unsubmitted"])
    require(set(a["unreached"]) <= missing, "unreached task has submission")
    require(a["status"] != "missing" or len(missing) == len(tasks), "missing session has submissions")
    return missing


def error_receipt(task, code):
    """A failed batch has no evidence about the outcome of an individual check."""
    return dict(pack=task.pack, task=task.slug[:6], solution_sha256=battle.sha(code),
                task_sha256=battle.sha(battle.encode(battle.identity(task))), verdict="fail",
                passed=None, total=len(battle.cases(task)), failed=[], critical_failed=[],
                error="process exited 1")


def result(folder, key, pack, task):
    editable = battle.TASKS[key].editable
    directory(folder, [editable, "receipt.json"])
    code = battle.file_bytes(folder / editable)
    receipt = load(folder / "receipt.json")
    reason = None
    if "error" in receipt:
        require(battle.encode(receipt) == battle.encode(error_receipt(battle.TASKS[key], code)),
                "invalid process failure receipt")
        reason = "Process exited 1 before a complete grade. No per-check results."
    else:
        community.check_receipt(receipt, key, pack, task, receipt.get("verdict"))
    require(code.strip() and receipt["solution_sha256"] == battle.sha(code), "solution digest mismatch")
    return {k: receipt[k] for k in ("verdict", "passed", "total", "failed", "critical_failed")}, reason


def session(folder, config, rep, catalog):
    directory(folder)
    attempt = load(folder / "attempt.json")
    missing = check_attempt(attempt, config, rep)
    directory(folder, (set(TASKS) - missing) | {"attempt.json"})
    results = {}
    for key in TASKS:
        pack, task = catalog[key]
        if key in missing:
            gap = attempt["status"] in ("partial", "infrastructure", "missing")
            if attempt["status"] == "missing":
                reason = "No session result"
            else:
                reason = "Not reached" if key in attempt["unreached"] else "No submission"
            row = dict(verdict="missing" if gap else "fail", passed=None, total=len(task["checks"]),
                       failed=[], critical_failed=[])
        else:
            row, reason = result(folder / key, key, pack, task)
        if attempt["status"] == "timeout":
            row["verdict"], reason = "fail", "Session timeout"
        results[key] = dict(row, reason=reason)
    return dict(attempt, evidence=True, results=results)


def build():
    series = ROOT / "series" / "flight-01"
    directory(series.parent)
    directory(series)
    design, roster = load(series / "design.json"), load(series / "roster.json")
    names = validate_plan(design, roster)
    withdrawn = withdrawals(series, design, roster)
    _, catalog = community.manifests(community.PACKS)
    require(set(catalog) == set(TASKS), "wrong task coverage in packs")
    tasks = []
    for key in TASKS:
        pack, task = catalog[key]
        source = battle.TASKS[key]
        battle.frozen(source)
        require(pack == source.pack and task["edit"] == source.editable
                and task["task_sha256"] == battle.sha(battle.encode(task["sha256"]))
                and task["checks"] == [dict(id=c["id"], critical=c["critical"]) for c in battle.cases(source)],
                "task metadata drift")
        tasks.append(dict(id=key, title=task["title"]))
    evidence = series / "evidence"
    directory(evidence, names)
    attempts = []
    for config in roster["configs"]:
        key = config["id"]
        directory(evidence / key, [f"r{i}" for i in REPS])
        for rep in REPS:
            try:
                attempts.append(session(evidence / key / f"r{rep}", key, rep, catalog))
            except ValueError as exc:
                raise ValueError(f"{key}/r{rep}: {exc}") from None
    snapshot = load(series / "snapshot.json")
    community.fields(snapshot, ("as_of_utc", "reported"))
    utc_minute(snapshot["as_of_utc"])
    require(type(snapshot["reported"]) is int and
            snapshot["reported"] == sum(a["status"] != "missing" for a in attempts),
            "stale snapshot coverage")
    require(all((a["started_utc"] or "") <= snapshot["as_of_utc"] for a in attempts),
            "attempt started after snapshot")
    return dict(id=design["id"], as_of_utc=snapshot["as_of_utc"], tasks=tasks, configs=roster["configs"], attempts=attempts,
                primary=design["primary"], repetitions=len(REPS), task_commit=roster["task_commit"],
                withdrawn=withdrawn)


def validate_study(data, study, series):
    """Check study membership and arithmetic. Never run either judge in this path."""
    if __package__:
        from . import booking_review as review
    else:
        import booking_review as review
    community.fields(study, ("original_judge_sha256", "revised_judge_sha256", "rows"))
    task = battle.TASKS["BB-016"]
    original = battle.file_bytes(task.path / task.entry)
    require(study["original_judge_sha256"] == battle.sha(original)
            and study["revised_judge_sha256"] == battle.sha(review.revise(original)), "judge mismatch")
    checks = battle.cases(task)
    ordered = [a for a in data["attempts"] if "BB-016" not in a["unsubmitted"]]
    require(isinstance(study["rows"], list) and len(ordered) == len(study["rows"]), "review coverage")
    for a, row in zip(ordered, study["rows"], strict=True):
        community.fields(row, ("config", "rep", "solution_sha256", "before", "after"))
        folder = series / "evidence" / a["config"] / f"r{a['rep']}" / "BB-016"
        receipt = load(folder / "receipt.json")
        require(type(row["rep"]) is int and (a["config"], a["rep"]) == (row["config"], row["rep"])
                and receipt["solution_sha256"] == row["solution_sha256"], "review identity")
        for stage in ("before", "after"):
            side = row[stage]
            community.fields(side, ("passed", "statuses"))
            statuses = side["statuses"]
            community.fields(statuses, (c["id"] for c in checks))
            require(all(isinstance(v, str) and v in review.STATUSES for v in statuses.values()),
                    "unknown judge status")
            score = review.score(statuses, checks)
            require(type(side["passed"]) is int and side["passed"] == score["passed"], "review count")
            if stage == "before":
                require(all(receipt[k] == v for k, v in score.items()), "review contradicts receipt")
        a["booking_review"] = {
            "invalid_before": "invalid-tests" in row["before"]["statuses"].values(),
            "revised_passed": row["after"]["passed"],
            "revised_misses": score["failed"],
        }


def outcome(attempt, key):
    """Distinguish a checker rejection from an executed test that failed."""
    result = attempt["results"][key]
    if result["verdict"] == "missing":
        return "missing"
    if attempt["status"] == "timeout":
        return "timeout"
    if key in attempt["unsubmitted"]:
        return "no-submission"
    if result["passed"] is None:
        return "process-exit"
    if key == "BB-016" and attempt.get("booking_review", {}).get("invalid_before"):
        return "file-rejected"
    return "graded"


def matrix_markdown(data):
    """Render the same snapshot on GitHub, including missing and diagnostic sessions."""
    runs = data["attempts"]
    seen = [a for a in runs if a["status"] != "missing"]
    flagged = sum(a["status"] == "protocol" for a in seen)
    node = sum(a["node_startup_error"] for a in seen)
    by_key = {(a["config"], a["rep"]): a for a in runs}
    review = [a["booking_review"] for a in seen if "booking_review" in a]
    rejected = [r for r in review if r["invalid_before"]]
    restored = sum(not r["revised_misses"] for r in rejected)
    submitted = sum(len(TASKS) - len(a["unsubmitted"]) for a in seen)
    exits = sum(outcome(a, key) == "process-exit" for a in seen for key in TASKS)
    no_files = sum(a["status"] in ("protocol", "complete") and len(a["unsubmitted"]) == len(TASKS)
                   for a in seen)
    visibility = []
    for observed in (True, False):
        group = [a for a in seen if ("opencode" in a["activity"]) == observed and "launcher" in a["activity"]]
        count = sum(a["status"] == "protocol" for a in group)
        visibility.append(f"{count}/{len(group)}" if group else "no sessions")
    state = "Interim snapshot" if len(seen) < len(runs) else "All slots reported"
    lines = [
        "# Flight 01 · results by run",
        "",
        "[Study and limits](../../series/flight-01/README.md) · [CSV](attempts.csv) · [JSON](results.json)",
        "",
        f"{state} · {data['as_of_utc']}",
        "",
        "**No ranking.** The planned Hy4 comparison has zero eligible pairs out of four. "
        "Both first runs used commands outside the launcher. These tables include diagnostic sessions.",
        "",
        f"**{len(seen)}/{len(runs)} sessions reported.** {flagged} flagged for diagnostic use. "
        f"{no_files} finished with no submissions. The archive has {submitted} submissions and "
        f"receipts, including {exits} process failures. Node failed to start during smoke tests "
        f"in {node} sessions.",
        "",
        f"Among sessions with launcher records, protocol flags appeared in {visibility[0]} "
        f"with additional OpenCode activity records and {visibility[1]} without them. "
        "Visibility and clients differ. These counts cannot measure relative compliance.",
        "",
        "Read each column from left to right for runs 1, 2 and 3. Each number counts tasks passed "
        "out of the scored tasks in that pack. A dagger (†) marks a protocol deviation. "
        "A dash means no scores. Rows follow roster order. Select a configuration for its evidence.",
        "",
        "| Configuration | Client | Original · 4 tasks | Upstream · 2 tasks |",
        "|---|---|---|---|",
    ]

    def column(attempts, keys):
        scores = []
        for a in attempts:
            verdicts = [a["results"][key]["verdict"] for key in keys]
            passed = verdicts.count("pass")
            total = passed + verdicts.count("fail")
            badge = "†" if a["status"] == "protocol" else ""
            scores.append((f"{passed}/{total}" if total else "—") + badge)
        return " · ".join(scores)

    for config in data["configs"]:
        key = config["id"]
        attempts = [by_key[key, rep] for rep in REPS]
        lines.append(f"| [{config['name']}](../../series/flight-01/evidence/{key}/) | {config['harness']} "
                     f"| {column(attempts, TASKS[:4])} | {column(attempts, TASKS[4:])} |")
    lines += [
        "",
        "## Where the scores come from",
        "",
        "Each row accounts for every scheduled session on that task. A process exit or a rejected test file "
        "fails its task. Missing observations and completed sessions without a submission remain "
        "separate. Figures include diagnostic sessions.",
        "",
        "| Task | Submitted | All checks pass | Check misses | File rejected | Process exited | Timeout | No submission | Missing |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for task in data["tasks"]:
        key = task["id"]
        states = [outcome(a, key) for a in runs]
        passed = sum(a["results"][key]["verdict"] == "pass" for a in runs)
        counts = [sum(key not in a["unsubmitted"] for a in runs), passed, states.count("graded") - passed]
        counts.extend(states.count(k) for k in ("file-rejected", "process-exit", "timeout", "no-submission", "missing"))
        lines.append(f"| {key} · {task['title']} | " + " | ".join(map(str, counts)) + " |")
    lines += [
        "",
        f"The [BB-016 sensitivity study](../../tasks/booking-review.md) reviewed {len(review)} suites. "
        f"The original judge rejected {len(rejected)} files before running tests. "
        f"Allowing `object` restored full credit to {restored} of those files. "
        "All scores above retain the original judge.",
        "",
        "Generated from the evidence tree by `python3 scripts/build_pilot.py`.",
        "",
    ]
    return "\n".join(lines)


def export_csv(data):
    """One row per planned task. Session fields deliberately omit non-additive durations."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("config", "run", "task", "pack", "position", "session_status", "protocol_flags",
                     "verdict", "checks_passed", "total", "failed_ids", "critical_failed_ids", "receipt",
                     "outcome_type", "review_passed"))
    for attempt in data["attempts"]:
        config, rep = attempt["config"], attempt["rep"]
        for index, task in enumerate(data["tasks"]):
            key = task["id"]
            result = attempt["results"][key]
            receipt = "" if key in attempt["unsubmitted"] else f"{config}/r{rep}/{key}/receipt.json"
            position = (index - 2 * (rep - 1)) % len(TASKS) + 1
            review = attempt.get("booking_review", {}) if key == "BB-016" else {}
            writer.writerow((config, rep, key, battle.TASKS[key].pack, position, attempt["status"],
                             " ".join(attempt["flags"]), result["verdict"], result["passed"], result["total"],
                             " ".join(result["failed"]), " ".join(result["critical_failed"]), receipt,
                             outcome(attempt, key), review.get("revised_passed")))
    return out.getvalue()


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="reject missing or stale outputs without writing")
    opts = parser.parse_args(args)
    try:
        data = build()
        series = ROOT / "series" / "flight-01"
        study = load(series / "booking-review.json")
        validate_study(data, study, series)
        text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
        require(not scan_text(json.dumps(data, ensure_ascii=False)), "possible private data in export")
        target = ROOT / "docs" / "pilot"
        directory(target.parent)
        directory(target)
        outputs = {"attempts.csv": export_csv(data), "results.json": text + "\n", "data.js": "window.PILOT = " + text.replace("<", "\\u003c") + ";\n"}
        outputs["README.md"] = matrix_markdown(data)
        outputs["booking-review.json"] = json.dumps(study, indent=2, allow_nan=False) + "\n"
        for name, value in outputs.items():
            path = target / name
            require(not path.is_symlink() and (not path.exists() or path.is_file()
                    and path.stat().st_nlink == 1), "unsafe output file")
            if opts.check:
                require(path.is_file() and path.read_bytes() == value.encode(), f"missing or stale {name}")
            else:
                path.write_bytes(value.encode())
        print(f"Flight 01: {len(data['attempts'])} sessions, {len(data['tasks'])} tasks per session.")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(str(exc) if isinstance(exc, ValueError) else "Pilot data or I/O error", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
