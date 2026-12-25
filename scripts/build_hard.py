"""Static Flight 02 validation and exports. Only --replay executes submitted code."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys

if __package__:
    from . import battle, build_pilot as pilot, community, hard
else:
    import battle
    import build_pilot as pilot
    import community
    import hard

ROOT = Path(__file__).resolve().parents[1]
SERIES = ROOT / "series" / "flight-02"
PUBLIC = ROOT / "docs" / "hard"
require = battle.require
REPS = (1, 2, 3)
ORIGINAL_SESSION_LIMIT_S = 45 * 60


def validate(result, key, task, code):
    require(code.strip() and result["solution_sha256"] == battle.sha(code), "submission digest mismatch")
    if "error" not in result:
        community.check_receipt(result, key, "pack-03", task, result.get("verdict"))
        return
    msg = result["error"]
    # POSIX return codes represent an exit status or a negated signal number.
    status = re.fullmatch(r"process exited (-?[1-9][0-9]{0,2})", msg) if isinstance(msg, str) else None
    require(msg in hard.ERRORS or status and -127 <= int(status[1]) <= 255, "bad batch error")
    expected = dict(pack="pack-03", task=key, task_sha256=task["task_sha256"],
                    solution_sha256=battle.sha(code), verdict="fail", passed=None,
                    total=len(task["checks"]), failed=[], critical_failed=[], error=msg)
    require(battle.encode(result) == battle.encode(expected), "bad batch failure receipt")


def attempt(folder, config, rep, catalog):
    pilot.directory(folder)
    a = pilot.load(folder / "attempt.json")
    missing = pilot.check_attempt(a, config["id"], rep, hard.TASKS, ("smoke-skipped",),
                                  extra_statuses=("disqualified",))
    status = a["status"]
    require(status not in ("partial", "timeout") and a["reported"] in (None, config["model"]), "unverified slot")
    planned_status = status
    if status in ("complete", "protocol"):
        require(a["elapsed_s"] is not None, "missing elapsed time")
        if a["elapsed_s"] > ORIGINAL_SESSION_LIMIT_S:
            planned_status = "timeout"
    else:
        require(a["reason"] and len(missing) == len(catalog), "ungraded session requires a reason")
    if status == "missing":
        require(a["started_utc"] is None and a["elapsed_s"] is None and a["reported"] is None
                and not (a["activity"] or a["smoke_attempts"] or a["node_startup_error"]),
                "missing slot has session observations")
    pilot.directory(folder, (set(catalog) - missing) | {"attempt.json"})
    results = {}
    for key, t in hard.TASKS.items():
        results[key] = None
        if key in missing:
            continue
        d = folder / key
        pilot.directory(d, [t.editable, "receipt.json"])
        code = battle.file_bytes(d / t.editable)
        result = pilot.load(d / "receipt.json")
        validate(result, key, catalog[key], code)
        results[key] = result
    return dict(a, results=results, planned_status=planned_status)


def build():
    design = pilot.load(SERIES / "design.json")
    configs = design["configs"]
    require(configs == pilot.load(SERIES.parent / "flight-01" / "roster.json")["configs"], "roster drift")
    catalog = pilot.load(hard.PACK)["tasks"]
    require(set(catalog) == set(hard.TASKS), "task coverage mismatch")
    tasks = []
    for key, t in hard.TASKS.items():
        hard.battle.frozen(t)
        info = catalog[key]
        require(info["task_sha256"] == battle.sha(battle.encode(battle.identity(t))) and
                info["checks"] == [dict(id=c["id"], critical=c["critical"]) for c in battle.cases(t)],
                "pack mismatch")
        tasks.append(dict(id=key, **{k: info[k] for k in ("title", "runtime", "slug", "edit", "brief", "checks")}))
    evidence = SERIES / "evidence"
    pilot.directory(evidence, [c["id"] for c in configs])
    attempts = []
    for config in configs:
        parent = evidence / config["id"]
        pilot.directory(parent, ("r1", "r2", "r3"))
        attempts.extend(attempt(parent / f"r{rep}", config, rep, catalog) for rep in REPS)
    snapshot = pilot.load(SERIES / "snapshot.json")
    community.fields(snapshot, ("reported", "as_of_utc"))
    pilot.utc_minute(snapshot["as_of_utc"])
    require(snapshot["reported"] == sum(a["status"] != "missing" for a in attempts), "stale snapshot")
    require(all((a["started_utc"] or "") <= snapshot["as_of_utc"] for a in attempts), "future result")
    return dict(id=design["id"], as_of_utc=snapshot["as_of_utc"], primary=design["primary"],
                configs=configs, tasks=tasks, attempts=attempts)


def replay(data):
    battle.ISOLATED = True
    matched = 0
    for a in data["attempts"]:
        for key, result in a["results"].items():
            if result is None:
                continue
            t = hard.TASKS[key]
            folder = SERIES / "evidence" / a["config"] / f"r{a['rep']}" / key
            try:
                hard.reproduce(t, battle.file_bytes(folder / t.editable), result)
            except ValueError as exc:
                raise ValueError(f"{folder.relative_to(ROOT)}: {exc}") from exc
            matched += 1
            print("MATCH", folder.relative_to(ROOT), flush=True)
    require(matched, "no receipts to replay")
    print(f"Matched {matched} receipts.")


def outcome(a, r):
    if a["status"] not in ("complete", "protocol"):
        return a["status"]
    if r is None:
        return "no submission"
    return r.get("error", r["verdict"])


def export_csv(data):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["config", "run", "status", "flags", "started_utc", "session_seconds", "task",
                     "outcome", "passed", "total", "misses", "critical_misses", "submission_sha256",
                     "planned_status", "planned_outcome"])
    for a in data["attempts"]:
        original = a["planned_status"]
        for key, result in a["results"].items():
            r = result or {}
            writer.writerow([a["config"], a["rep"], a["status"], " ".join(a["flags"]),
                             a["started_utc"], a["elapsed_s"], key, outcome(a, result), r.get("passed"),
                             r.get("total"), " ".join(r.get("failed", [])), " ".join(r.get("critical_failed", [])),
                             r.get("solution_sha256"), original,
                             "timeout" if original == "timeout" else outcome(a, result)])
    return out.getvalue()


def passes(a):
    return sum(bool(r and r["verdict"] == "pass") for r in a["results"].values())


def eligible_first(data):
    # Keep the predeclared comparison on the original admission rule.
    return {a["config"]: a for a in data["attempts"]
            if a["rep"] == 1 and a.get("planned_status", a["status"]) == "complete"}


def contrast(data):
    first = eligible_first(data)
    if any(k not in first for k in data["primary"]):
        return "No eligible first-run pairs. At least one first session has a flag or an unavailable grade."
    left, right = (first[k]["results"] for k in data["primary"])
    require(left.keys() == right.keys() and len(left) == len(hard.TASKS), "incomplete task pairing")
    left_passed, right_passed = (
        {k for k, r in results.items() if r and r["verdict"] == "pass"} for results in (left, right)
    )
    a, b = len(left_passed - right_passed), len(right_passed - left_passed)
    both = len(left_passed & right_passed)
    neither = len(left) - len(left_passed | right_passed)
    return (f"Six eligible first-run pairs. Both passed {both}. Only MAI Code 2 passed {a}. "
            f"Only Flash passed {b}. Neither passed {neither}.")


def paired_receipts(data):
    first = eligible_first(data)
    if any(k not in first for k in data["primary"]):
        return []
    rows = ["| Task | MAI Code 2 | MAI Code 2 Flash |", "|---|---|---|"]
    for task in data["tasks"]:
        key = task["id"]
        cells = [task["title"]]
        for config in data["primary"]:
            r = first[config]["results"][key]
            if not r:
                cells.append("No submission")
                continue
            label = r.get("error") or ("Pass" if r["verdict"] == "pass" else f"Fail ({r['passed']}/{r['total']})")
            cells.append(f"[{label}](../../series/flight-02/evidence/{config}/r1/{key}/receipt.json)")
        rows.append("| " + " | ".join(cells) + " |")
    return rows + [""]


def coverage_table(runs):
    rows = ["| Session outcome | Sessions | Task slots | Programs graded | Passes | No answer | Ungraded |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for status, label in (("complete", "Eligible"), ("protocol", "Diagnostic only"),
                          ("infrastructure", "Infrastructure"), ("disqualified", "Disqualified"),
                          ("missing", "Pending")):
        group = [a for a in runs if a["status"] == status]
        if not group:
            continue
        slots = sum(len(a["results"]) for a in group)
        graded = sum(r is not None for a in group for r in a["results"].values())
        passed = sum(passes(a) for a in group)
        unanswered = slots - graded if status in ("complete", "protocol") else 0
        rows.append(f"| {label} | {len(group)} | {slots} | {graded} | {passed} | "
                    f"{unanswered} | {slots - graded - unanswered} |")
    return rows


def markdown(data):
    runs = data["attempts"]
    seen = sum(a["status"] != "missing" for a in runs)
    flagged = sum(a["status"] == "protocol" for a in runs)
    infrastructure = sum(a["status"] == "infrastructure" for a in runs)
    excluded = sum(a["status"] == "disqualified" for a in runs)
    submissions = sum(bool(r) for a in runs for r in a["results"].values())
    late = [a for a in runs if a["planned_status"] == "timeout"]
    extra = sum(bool(r) for a in late for r in a["results"].values())
    rows = ["# Flight 02 · Harder maintenance tasks", "",
            "[Plan](../../series/flight-02/plan.md) · [Post-hoc amendment](../../series/flight-02/amendment.md) · "
            "[Task guide](../../tasks/pack-03.md) · "
            "[CSV](attempts.csv) · [JSON](results.json)", "",
            f"**{seen}/{len(runs)} sessions reported** as of {data['as_of_utc']}. "
            f"{submissions} graded submissions, {flagged} diagnostic sessions, "
            f"{infrastructure} infrastructure interruptions, {excluded} disqualified.", "",
            "## First attempt · MAI Code 2 and MAI Code 2 Flash", "", contrast(data), "",
            *paired_receipts(data),
            "Six tasks share one context. Later runs use different orders. Keep this series separate "
            "from Flight 01. The results describe these configurations on these tasks only.", "",
            "[Replay the two-cent refund](../../series/flight-02/settlement.md) · "
            "[Findings and limitations](../../series/flight-02/README.md#what-the-63-sessions-show)", "",
            "## Coverage", "",
            *coverage_table(runs), "",
            "An unanswered task in a completed session counts as a workflow failure. "
            "An interrupted or disqualified session has no grades, even if the agent wrote files. "
            "Only eligible sessions can enter paired comparisons. The two sides must also share the same run and task.", "",
            "## All runs", "",
            "**No session deadline.** We removed the 45-minute rule after seeing interim results. "
            f"‡ marks the {len(late)} completed sessions the original rule excluded. "
            f"Under that rule, {submissions - extra} submissions received grades. "
            f"The amended view includes {extra} additional submissions. "
            "The 15-second execution limit still applies to every test batch. "
            "See the [amendment](../../series/flight-02/amendment.md) for both views and the CSV fields.", "",
            "Full passes out of six tasks by repetition. † marks diagnostic sessions. "
            "A missing answer in a completed session fails its task. Unscored sessions show the reason category. "
            "OpenCode Go hit its shared five-hour limit in runs 1 and 3. "
            "All Copilot model names reflect the requested configurations. Its client supplied no model ID.", "",
            "| Configuration | Client | First | Second | Third |", "|---|---|---|---|---|"]
    for c in data["configs"]:
        cells = []
        for a in runs:
            if a["config"] == c["id"]:
                flag = "†" if a["flags"] else ""
                if a["planned_status"] == "timeout":
                    flag += "‡"
                label = f"{passes(a)}/6{flag}" if a["status"] in ("complete", "protocol") else a["status"]
                cells.append(f"[{label}](../../series/flight-02/evidence/{a['config']}/r{a['rep']}/)")
        rows.append(f"| {c['name']} | {c['harness']} | " + " | ".join(cells) + " |")
    if excluded:
        rows.extend(["", "### Disqualified sessions", "",
                     "These runs have no grades. All six solutions are withheld."])
        for a in runs:
            if a["status"] == "disqualified":
                name = next(c["name"] for c in data["configs"] if c["id"] == a["config"])
                path = f"../../series/flight-02/evidence/{a['config']}/r{a['rep']}/attempt.json"
                rows.extend(["", f"- [{name} · run {a['rep']}]({path}) — {a['reason']}"])
    rows.extend(["", "## Task outcomes", "", "Includes all graded files, including diagnostic sessions. "
                 "The last two columns separate missing answers in completed sessions from unscored slots.", "",
                 "| Task | Passed | Check misses | Batch errors | No answer | Unscored |",
                 "|---|---:|---:|---:|---:|---:|"])
    for t in data["tasks"]:
        outcomes = [outcome(a, a["results"][t["id"]]) for a in runs]
        values = [outcomes.count(k) for k in ("pass", "fail")]
        gaps = sum(outcomes.count(k) for k in ("missing", "infrastructure", "timeout", "disqualified"))
        absent = outcomes.count("no submission")
        values += [len(runs) - sum(values) - gaps - absent, absent, gaps]
        rows.append(f"| [{t['title']}](../../tasks/{t['slug']}/task.md) | " + " | ".join(map(str, values)) + " |")
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--replay", action="store_true", help="execute all submissions in OS isolation")
    args = parser.parse_args()
    try:
        data = build()
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        outputs = {"results.json": raw + "\n", "data.js": "window.HARD = " + raw.replace("<", "\\u003c") + ";\n",
                   "attempts.csv": export_csv(data), "README.md": markdown(data)}
        for name, value in outputs.items():
            dest = PUBLIC / name
            if args.check or args.replay:
                require(dest.read_bytes() == value.encode(), f"stale {name}")
            else:
                PUBLIC.mkdir(exist_ok=True)
                dest.write_bytes(value.encode())
        print(outputs["README.md"].splitlines()[4])
        if args.replay:
            replay(data)
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"Flight 02 verification stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
