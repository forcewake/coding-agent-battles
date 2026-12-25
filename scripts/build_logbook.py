#!/usr/bin/env python3
"""Verify the retrospective extracts and rebuild the offline viewer and CSVs.

These checks establish internal consistency and detect changes to the extracts.
Neither a checksum nor a recomputation proves a private run actually happened.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "docs" / "rounds"
HY = ("hy-none", "hy-high")
# Explicit coverage keeps an omitted task, lane or repair from shrinking a denominator.
MATRIX = {
    "field-14": (
        "formula dutch map chart release garmin stream transcript upgrade store feedback context pen bid".split(),
        (*HY, "ds-low", "ds-high", "ds-max", "mai"),
        [],
    ),
    "browser-3": (
        ["vision", "ui", "play"],
        (*HY, "ds-high"),
        [f"browser-3.play.{lane}.2" for lane in HY],
    ),
}
# Intentionally not updated by the builder. Review changes alongside a correction note.
SNAPSHOTS = {
    "field-14": "2d0ae26a7162b59f529ff20487ab03959b16aec54b458b25a1058cc69285b917",
    "browser-3": "a9363f28c00a91be4681139fa6de332962b0b9e73d8d1b05708d70bc0a1ffbbe",
}
COUNTS = "ms calls tools uncached cached output reasoning".split()
COLUMNS = [
    "id", "task", "lane", "attempt", "parent", "prompt_sha256", "result_sha256",
    *COUNTS, "usd", "outside_launcher", "git_summary", "failed",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def exact(obj, names, context):
    require(isinstance(obj, dict) and obj.keys() == set(names), f"{context}: unexpected or missing fields")


def strings(obj, names, context):
    for name in names.split():
        value = obj[name]
        require(isinstance(value, str) and value.strip(), f"{context}: invalid {name}")


def digest(value, context):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), f"{context}: invalid SHA-256")


def identifiers(items, context):
    require(isinstance(items, list) and all(
        isinstance(x, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", x)
        and x not in ("constructor", "prototype") for x in items
    ), f"{context}: invalid check list")
    require(len(set(items)) == len(items), f"{context}: repeated check")


def counter(n):
    return type(n) is int and 0 <= n < 2**53


def validate_round(name, meta):
    tasks, lanes, repairs = MATRIX[name]
    exact(meta, "id title description lanes tasks repairs".split(), name)
    require(meta["id"] == name, f"{name}: wrong round")
    strings(meta, "title description", name)
    exact(meta["tasks"], tasks, f"{name} tasks")
    exact(meta["lanes"], lanes, f"{name} lanes")
    require(meta["repairs"] == repairs or meta["repairs"] == repairs[::-1], f"{name}: wrong repairs")
    for lane, config in meta["lanes"].items():
        fields = "label model provider variant version date"
        exact(config, [*fields.split(), "rates"], lane)
        strings(config, fields, lane)
        stamp = config["date"]
        require(date.fromisoformat(stamp).isoformat() == stamp, f"{lane}: invalid date")
        rates = config["rates"]
        require(isinstance(rates, list) and len(rates) == 3 and all(
            isinstance(x, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,6})?", x)
            for x in rates
        ), f"{lane}: invalid rates")
    for task, details in meta["tasks"].items():
        fields = "title area description grader"
        exact(details, [*fields.split(), "freeze_sha256", "checks", "critical"], task)
        strings(details, fields, task)
        digest(details["freeze_sha256"], task)
        identifiers(details["checks"], task)
        identifiers(details["critical"], task)
        require(details["critical"] and set(details["critical"]) <= set(details["checks"]),
                f"{task}: missing or unknown critical check")


def validate_row(meta, row):
    exact(row, COLUMNS, "attempt")
    task, lane, n = row["task"], row["lane"], row["attempt"]
    require(isinstance(task, str) and task in meta["tasks"], "unknown task")
    require(isinstance(lane, str) and lane in meta["lanes"], "unknown lane")
    require(type(n) is int and n in (1, 2), "invalid attempt number")
    prefix = f"{meta['id']}.{task}.{lane}."
    rid = prefix + str(n)
    require(row["id"] == rid, f"{rid}: wrong id")
    require(row["parent"] == (prefix + "1" if n == 2 else None), f"{rid}: wrong parent")
    if n == 2:
        require(rid in meta["repairs"], f"{rid}: undeclared repair")
    for key in ("prompt_sha256", "result_sha256"):
        digest(row[key], rid)
    require(all(counter(row[k]) for k in COUNTS), f"{rid}: invalid counter")
    require(row["ms"] and row["calls"], f"{rid}: empty run")
    require(row["reasoning"] <= row["output"], f"{rid}: reasoning exceeds output")
    outside = row["outside_launcher"]
    require(outside is None or (counter(outside) and outside <= row["tools"]), f"{rid}: invalid outside_launcher")
    require(row["git_summary"] is None or type(row["git_summary"]) is bool, f"{rid}: invalid git_summary")
    identifiers(row["failed"], rid)
    require(set(row["failed"]) <= set(meta["tasks"][task]["checks"]), f"{rid}: unknown failed check")
    rates = meta["lanes"][lane]["rates"]
    # Output already includes reasoning. Do not charge a second time.
    amount = sum(Decimal(rate) * row[k] for rate, k in zip(rates, ("uncached", "cached", "output"))) / 1_000_000
    require(row["usd"] == f"{amount:.9f}", f"{rid}: price mismatch")


def read_round(root, name):
    folder = root / name
    meta = json.loads((folder / "round.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    validate_round(name, meta)
    remaining = {f"{name}.{task}.{lane}.1" for task in meta["tasks"] for lane in meta["lanes"]}
    remaining.update(meta["repairs"])
    rows = []
    with (folder / "attempts.jsonl").open(encoding="utf-8") as source:
        for i, line in enumerate(source, 1):
            try:
                row = json.loads(line, object_pairs_hook=unique_object)
                validate_row(meta, row)
                require(row["id"] in remaining, "duplicate attempt")
            except ValueError as exc:
                raise ValueError(f"{name}/attempts.jsonl:{i}: {exc}") from exc
            remaining.remove(row["id"])
            rows.append(row)
    require(not remaining, f"{name}: missing attempts {sorted(remaining)}")
    return {**meta, "attempts": rows}


def fingerprint(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def export_csv(data):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, [*COLUMNS, "passed", "total", "critical_failed", "clean"], lineterminator="\n")
    writer.writeheader()
    for row in data["attempts"]:
        task = data["tasks"][row["task"]]
        total = len(task["checks"])
        failed = row["failed"]
        writer.writerow({
            **row, "failed": " ".join(failed), "passed": total - len(failed), "total": total,
            "critical_failed": len(set(failed) & set(task["critical"])), "clean": not failed,
        })
    return buf.getvalue()


def export_js(rounds):
    # ASCII also escapes JS line separators. Prevent closing embedded script tags.
    payload = json.dumps(rounds, ensure_ascii=True, indent=2, allow_nan=False).replace("<", "\\u003c")
    return f"window.LOGBOOK = {payload};\n"


def build(root, check):
    outputs = {}
    rounds = []
    for name in MATRIX:
        data = read_round(root, name)
        require(fingerprint(data) == SNAPSHOTS[name], f"{name}: snapshot changed, review before publishing")
        outputs[root / name / "attempts.csv"] = export_csv(data)
        rounds.append(data)
    outputs[root / "data.js"] = export_js(rounds)
    # Validate both rounds before writing anything. Check mode never opens files for writing.
    for path, content in outputs.items():
        raw = content.encode("utf-8")
        if check:
            require(path.is_file() and path.read_bytes() == raw, f"stale {path.relative_to(root)}, run scripts/build_logbook.py")
        else:
            path.write_bytes(raw)
    return sum(len(r["attempts"]) for r in rounds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare generated files without writing")
    args = parser.parse_args()
    try:
        count = build(ROOT, args.check)
    except (ValueError, OSError) as exc:
        sys.exit(f"Logbook: {exc}")
    print(f"{'Verified' if args.check else 'Built'} {len(MATRIX)} rounds, {count} attempts including repairs.")


if __name__ == "__main__":
    main()
