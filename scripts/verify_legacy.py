#!/usr/bin/env python3
"""Offline verifier for the frozen 2026-06-22 legacy corpus (12 scenarios x 6 agents).

Recomputes what docs/site-data.json publishes from committed evidence in runs/
and tasks/. Standard library only; it reads files and never writes, runs
fixtures, or uses the network.

Two outcomes are kept apart:
  * PROBLEM  - evidence and published data disagree in a way nobody has recorded.
               Exit status 1.
  * KNOWN    - a defect in the published numbers that is recorded in KNOWN below
               with its exact scope. It is always printed. If the defect changes
               size, spreads, or disappears, that is a PROBLEM too.

A pass means "consistent with the committed evidence, apart from the listed
defects". It does not mean the evidence is authentic or the ranking is fair.
See docs/audit/legacy-reconciliation.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

DATE = "2026-06-22"
AGENTS = ("opencode", "claude-code", "mimo", "pi", "codex-cli", "agy")
RUNS = {  # scenario -> (task directory, run directory)
    "BB-001": ("BB-001-broken-cli-argument", f"{DATE}-bb-001-broken-cli-argument-current-rerun"),
    "BB-002": ("BB-002-csv-edge-case-parser", f"{DATE}-bb-002-csv-edge-case-parser"),
    "BB-003": ("BB-003-json-export-cli", f"{DATE}-bb-003-json-export-cli-current-rerun"),
    "BB-004": ("BB-004-markdown-table-normalizer", f"{DATE}-bb-004-markdown-table-normalizer"),
    "BB-005": ("BB-005-fastapi-auth-middleware-bug", f"{DATE}-bb-005-fastapi-auth-middleware-bug"),
    "BB-006": ("BB-006-react-filter-search-ui", f"{DATE}-bb-006-react-filter-search-ui"),
    "BB-007": ("BB-007-sqlite-migration-rollback", f"{DATE}-bb-007-sqlite-migration-rollback"),
    "BB-008": ("BB-008-monorepo-dependency-upgrade", f"{DATE}-bb-008-monorepo-dependency-upgrade"),
    "BB-009": ("BB-009-observability-instrumentation", f"{DATE}-bb-009-observability-instrumentation"),
    "BB-010": ("BB-010-docx-extraction-quality-fix", f"{DATE}-bb-010-docx-extraction-quality-fix"),
    "BB-011": ("BB-011-greenfield-mini-product", f"{DATE}-bb-011-greenfield-mini-product"),
    "BB-012": ("BB-012-unknown-repo-leverage-task", f"{DATE}-bb-012-unknown-repo-leverage-task"),
}

# USD per million tokens (input, cached input, output), as recorded by the legacy
# round. The verifier checks arithmetic, not whether these were the list prices.
PRICES = {"glm-5.2": (1.4, 0.26, 4.4), "gpt-5.5": (5.0, 0.5, 30.0)}
CLAUDE_CLI_PRICES = (5.0, 0.5, 25.0)  # reproduces every Claude "vendorCost"

# SHA-256 of each scenario's runs/<run> and tasks/<task> trees at audit time.
# Catches coordinated edits that keep all copies consistent. It pins the audited
# bytes; it cannot show how those bytes were originally produced.
# The 12 agy-cli.log files use the privacy redactions listed in the audit.
DIGESTS: dict[str, str] = {
    "BB-001": "9adb49fc8e4bb89b2a9f5f356c65780fd28b7bcebbf008c8b37f74589655fcc4",
    "BB-002": "5d59da53f70488255ba6a91cbdd21b3b4416b074dbf2a73e6e73fb826f7862ba",
    "BB-003": "61bd547105cc5feed7ddf674aae8b5b0e2e92e6c0c4799867611e5c93bbc293e",
    "BB-004": "603db2f0449cc7393c28c9422acd509e5b4048acf6a1e9ad4a979c82fb61da46",
    "BB-005": "d4a66e280903ee48ba0b34eb5f6d4eea4c18f80fc33823ac2ed87a06208e1693",
    "BB-006": "b665600824fe9e31122cee2d4914e9b41f6268ffa8a72554a96b2b857ce88977",
    "BB-007": "e417f8654da286acc56113a18941bb081b99774cb6a06d4fc931af285f168e2a",
    "BB-008": "22343cdae7949e824d0ffd3d3c372948528184054a45eb128d71b58f9ac5fec6",
    "BB-009": "8e7939b4cbc820d1fb91155f517a2ddbd1ac71e174d1367e2aa851830189be77",
    "BB-010": "fa160171037f6f6f7d1af0b77364fc52795d5c29e2425594c83fc45209ee2070",
    "BB-011": "ca65bdc3b1c8512c6344bb1d4a5c14665d2eda04a4772e57b63c8eef261ae881",
    "BB-012": "61a19c91cfba03e4944bdab5c4de673f716a9a89087877f8b1015c3c897a91c9",
}

EVERY = frozenset(RUNS)
_all = lambda agent, scenarios=EVERY: frozenset(f"{s}/{agent}" for s in scenarios)
_no_smoke = EVERY - {"BB-001", "BB-003", "BB-005"}
_agy_failed = frozenset({"BB-005/agy", "BB-009/agy"})

# id -> (what is wrong with the published data, exact scope)
KNOWN: dict[str, tuple[str, frozenset[str]]] = {
    "codex-reasoning-billed-twice": (
        "Published Codex cost adds reasoning tokens on top of output tokens that already "
        "include them. The row's vendorCost is the corrected figure.", _all("codex-cli")),
    "opencode-breakdown-incomplete": (
        "Token breakdown omits tokens that are in the total. Published cost is reproduced "
        "only if the omitted tokens are billed as output (probably reasoning).", _all("opencode")),
    "claude-vendor-cost-not-a-glm-price": (
        "vendorCost, shown as 'native', equals $5/$0.50/$25 per Mtok, not the configured "
        "GLM-5.2 price. It is a CLI estimate, not a bill.", _all("claude-code")),
    "zero-vendor-cost-means-unknown": (
        "vendorCost 0.0 means the tool reported no price, not that the run was free.",
        _all("pi") | _all("mimo")),
    "smoke-flag-without-smoke-step": (
        "smoke=true was copied from the verdict. The verifier log shows only the test "
        "suite, no separate smoke step.",
        frozenset(f"{s}/{a}" for s in _no_smoke for a in AGENTS) - _agy_failed),
    "red-flag-is-harness-constant": (
        "red=true was hard-coded for every row. The failing baseline was captured once per "
        "scenario by the harness, not by the agent.",
        frozenset(f"{s}/{a}" for s in RUNS for a in AGENTS)),
    "execution-score-is-verdict-plus-speed": (
        "Execution quality is exactly 90 (PASS) or 20 (FAIL) plus up to 10 for speed. It "
        "contains no independent quality signal; patch is likewise 100 or 0 by verdict.",
        frozenset(f"{s}/{a}" for s in RUNS for a in AGENTS)),
    "failed-run-sets-speed-scale": (
        "The fastest run failed, yet it defines the speed scale for the passing runs.",
        frozenset({"BB-009"})),
    "best-execution-tie-hidden": (
        "processBest names one agent although several share the top score.",
        frozenset({"BB-001", "BB-006", "BB-008", "BB-010", "BB-011"})),
    "failed-run-made-no-change": (
        "The failing run has an empty diff and a clean exit; its log ends while waiting for "
        "verify.py. FAIL is right, but this is not evidence of a wrong patch.", _agy_failed),
    "pi-transcript-truncated": (
        "The public transcript is cut in the middle. Its final agent_end record still "
        "carries complete usage, which is what is checked.",
        _all("pi", EVERY - {"BB-001", "BB-003"})),
    "codex-used-global-skills": (
        "The log shows Codex reading skill files from the operator's global plugin cache, "
        "so its setup was not a clean install.", _all("codex-cli")),
}

SKIP = {"__pycache__", ".pytest_cache", ".venv", "node_modules", ".git", ".DS_Store"}
MONEY = 1.000001e-6  # published values are rounded to six decimals


class Corpus:
    """Read-only view of the repository. `overlay` replaces files in memory (None deletes)."""

    def __init__(self, root: Path, overlay: dict[str, bytes | None] | None = None, base: "Corpus | None" = None):
        self.root = root
        self.overlay = overlay or {}
        self._bytes = base._bytes if base else {}
        self._trees = base._trees if base else {}

    def read(self, path: str) -> bytes:
        if path in self.overlay:
            data = self.overlay[path]
            if data is None:
                raise FileNotFoundError(path)
            return data
        if path not in self._bytes:
            self._bytes[path] = (self.root / path).read_bytes()
        return self._bytes[path]

    def text(self, path: str) -> str:
        return self.read(path).decode("utf-8", "replace")

    def json(self, path: str):
        return json.loads(self.read(path))

    def files(self, top: str) -> list[str]:
        if top not in self._trees:
            self._trees[top] = {
                p.relative_to(self.root).as_posix() for p in (self.root / top).rglob("*")
                if p.is_file() and not SKIP.intersection(p.relative_to(self.root).parts)
                and not any(part.endswith(".egg-info") for part in p.parts)}
        found = set(self._trees[top])
        for path, data in self.overlay.items():
            if path.startswith(top + "/"):
                (found.discard if data is None else found.add)(path)
        return sorted(found)


class Report:
    def __init__(self):
        self.problems: list[dict[str, str]] = []
        self.seen: dict[str, set[str]] = {k: set() for k in KNOWN}
        self.checks = 0
        self.facts: dict[str, object] = {}

    def problem(self, code: str, where: str, detail: str, action: str) -> None:
        self.problems.append({"code": code, "where": where, "detail": detail, "action": action})

    def check(self, ok: bool, code: str, where: str, detail: str, action: str) -> bool:
        self.checks += 1
        if not ok:
            self.problem(code, where, detail, action)
        return ok

    def equal(self, got, want, code: str, where: str, action: str) -> bool:
        return self.check(got == want, code, where, f"published {got!r}, evidence gives {want!r}", action)


def near(a, b, tolerance: float = MONEY) -> bool:
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
               for x in (a, b)) and abs(a - b) <= tolerance


def dollars(prices, fresh, cached, output) -> float:
    return (fresh * prices[0] + cached * prices[1] + output * prices[2]) / 1e6


def digest(corpus: Corpus, sid: str) -> str:
    task, run = RUNS[sid]
    h = hashlib.sha256()
    for top in (f"runs/{run}", f"tasks/{task}"):
        for path in corpus.files(top):
            h.update(path.encode() + b"\0" + hashlib.sha256(corpus.read(path)).digest())
    return h.hexdigest()


def apply_patch(original: dict[str, str], patch: str) -> dict[str, str]:
    """Apply a plain `git diff` that modifies existing text files. Raises ValueError otherwise."""
    result = dict(original)
    for section in re.split(r"(?m)^(?=diff --git )", patch):
        if not section.strip():
            continue
        name = re.search(r"(?m)^\+\+\+ b/(.+)$", section)
        if not name or name[1] not in original:
            raise ValueError("patch does not modify a fixture file")
        source, out, pos = original[name[1]].splitlines(keepends=True), [], 0
        lines = section.splitlines(keepends=True)
        i = 0
        while i < len(lines):
            hunk = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[i])
            i += 1
            if not hunk:
                continue
            old, new = int(hunk[2] or 1), int(hunk[4] or 1)
            start = int(hunk[1]) - (1 if old else 0)
            out += source[pos:start]
            pos = start
            while (old > 0 or new > 0) and i < len(lines):
                mark, body = lines[i][:1], lines[i][1:]
                i += 1
                if i < len(lines) and lines[i].startswith("\\"):
                    body, i = body.rstrip("\n"), i + 1
                if mark == "\n":  # blank context line whose leading space was stripped
                    mark, body = " ", "\n"
                if mark in " -":
                    if source[pos:pos + 1] != [body]:
                        raise ValueError(f"context mismatch in {name[1]}")
                    pos, old = pos + 1, old - 1
                if mark in " +":
                    out.append(body)
                    new -= 1
            if old or new:
                raise ValueError(f"incomplete hunk in {name[1]}")
        result[name[1]] = "".join(out + source[pos:])
    return result


def log_outcome(log: str) -> str | None:
    """PASS/FAIL as shown by the test runner's own summary in a verifier log."""
    failed = re.findall(r"\b(\d+) failed\b|^(?:ℹ|#) fail (\d+)$", log, re.M)
    passed = re.findall(r"\b(\d+) passed\b|^(?:ℹ|#) pass (\d+)$", log, re.M)
    if any(int(a or b) for a, b in failed):
        return "FAIL"
    return "PASS" if any(int(a or b) for a, b in passed) else None


def has_smoke_step(log: str) -> bool:
    commands = [line for line in log.splitlines() if re.match(r"(\$|\[run\]) ", line)]
    return any(" pytest" not in c and " pip " not in c for c in commands)


def check_run_evidence(c: Corpus, r: Report, sid: str, row: dict) -> None:
    """Verdict, exits, wall time and patch against the raw run directory."""
    task, run = RUNS[sid]
    aid = row["id"]
    where, base = f"{sid}/{aid}", f"runs/{run}/agents/{aid}"
    fix = "Restore the audited file, or correct the published row and re-audit."

    result = c.json(f"{base}/result.json")
    for key in ("verdict", "wall", "agentExit", "verifyExit"):
        r.equal(row[key], result[key], f"row-{key}", where, fix)
    r.equal((result["runId"], result["task"], result["agent"]), (run, task, aid), "result-identity", where, fix)

    meta = dict(line.split("=", 1) for line in c.text(f"{base}/agent-meta.txt").splitlines() if "=" in line)
    r.equal((result["wall"], str(result["agentExit"]), str(result["agentTimedOut"]), run, aid),
            (float(meta["wall_seconds"]), meta["exit_code"], meta["timed_out"], meta["run_id"], meta["agent"]),
            "meta-disagrees", where, fix)

    log = c.text(f"{base}/verify.log")
    r.equal(result["verdict"], "PASS" if result["verifyExit"] == 0 else "FAIL", "verdict-vs-exit", where, fix)
    r.equal(result["verdict"], log_outcome(log), "verdict-vs-log", where, fix)

    # The committed patch, applied to the committed fixture, must give the committed workspace.
    def tree(top):
        return {p[len(top) + 1:]: c.read(p).decode("utf-8", "surrogateescape") for p in c.files(top)}
    fixture, workspace = tree(f"tasks/{task}/fixture"), tree(f"{base}/workspace")
    patch = c.read(f"{base}/diff.patch").decode("utf-8", "surrogateescape")
    try:
        patched, detail = apply_patch(fixture, patch), "fixture + diff.patch differs from workspace"
    except ValueError as exc:
        patched, detail = None, str(exc)
    r.check(patched == workspace, "patch-mismatch", where, detail, fix)
    changed = {p for p in fixture.keys() | workspace.keys() if fixture.get(p) != workspace.get(p)}
    guarded = sorted(p for p in changed if p == "verify.py" or {"test", "tests"} & set(p.split("/")[:-1]))
    r.check(not guarded, "tests-modified", where, f"agent changed {guarded}",
            "Treat the verdict as invalid until re-verified with pristine tests.")

    if row["smoke"] and not has_smoke_step(log):
        r.seen["smoke-flag-without-smoke-step"].add(where)
    if row["red"]:
        r.seen["red-flag-is-harness-constant"].add(where)
    if result["verdict"] == "FAIL" and not patch.strip() and result["agentExit"] == 0:
        r.seen["failed-run-made-no-change"].add(where)


def check_telemetry(c: Corpus, r: Report, sid: str, row: dict) -> float | None:
    """Tokens and cost. Returns the corrected cost, or None when unavailable."""
    aid, where = row["id"], f"{sid}/{row['id']}"
    base = f"runs/{RUNS[sid][1]}/agents/{aid}"
    fix = "Do not edit the number by hand; re-derive it from the source named in telemetry_source."
    if aid == "agy":
        r.check(row["tokens"] is None and row["cost"] is None and row["telemetry_strategy"] == "unavailable",
                "agy-telemetry", where, "agy has no committed token source, so tokens and cost must be null",
                "Commit a token source for agy before publishing a value.")
        return None

    b = row["token_breakdown"]
    fresh, cached, created, output, reasoning = (
        b[k] for k in ("input", "cache_read", "cache_creation", "output", "reasoning"))
    r.check(all(type(v) is int and v >= 0 for v in b.values()), "breakdown-type", where,
            "token counts must be non-negative integers", fix)
    r.equal(created, 0, "cache-creation", where, "Cache writes are not priced by the published formula; add a price.")
    visible = fresh + cached + created + output
    prices = PRICES["gpt-5.5" if aid == "codex-cli" else "glm-5.2"]
    plain = dollars(prices, fresh, cached, output)
    correct = row["cost"]

    if aid == "codex-cli":
        r.equal(row["tokens"], visible, "token-total", where, fix)
        log = c.text(f"{base}/agent.log")
        used = re.search(r"(?m)^tokens used\n([\d,]+)$", log)
        r.equal(fresh + output, int(used[1].replace(",", "")) if used else None, "codex-log-tokens", where, fix)
        r.check(reasoning <= output, "codex-reasoning", where, "reasoning exceeds output", fix)
        twice = near(row["cost"], plain + reasoning * prices[2] / 1e6) and reasoning > 0
        if twice and near(row["vendorCost"], plain):
            r.seen["codex-reasoning-billed-twice"].add(where)
        else:
            r.check(near(row["cost"], plain), "cost-arithmetic", where,
                    f"published {row['cost']!r}, tokens give {plain:.6f}", fix)
        correct = plain
        if "/.codex/plugins/" in log and "/skills/" in log:
            r.seen["codex-used-global-skills"].add(where)
    elif aid == "opencode":
        gap = row["tokens"] - visible
        r.check(gap >= 0 and near(row["cost"], plain + gap * prices[2] / 1e6) and near(row["vendorCost"], row["cost"]),
                "cost-arithmetic", where, f"cost {row['cost']!r} is not explained by the breakdown plus {gap} omitted tokens", fix)
        if gap and reasoning == 0:
            r.seen["opencode-breakdown-incomplete"].add(where)
    else:
        r.equal(row["tokens"], visible + reasoning, "token-total", where, fix)
        want = plain + reasoning * prices[2] / 1e6
        r.check(near(row["cost"], want), "cost-arithmetic", where, f"published {row['cost']!r}, tokens give {want:.6f}", fix)

    if aid == "claude-code":
        raw = c.json(f"{base}/agent-output.json")
        u = raw["usage"]
        r.equal((fresh, cached, created, output),
                (u["input_tokens"], u["cache_read_input_tokens"], u["cache_creation_input_tokens"], u["output_tokens"]),
                "raw-usage", where, fix)
        r.equal(list(raw["modelUsage"]), [row["model"]], "raw-model", where, fix)
        r.check(near(row["vendorCost"], raw["total_cost_usd"]), "vendor-cost", where,
                f"published {row['vendorCost']!r}, raw output says {raw['total_cost_usd']!r}", fix)
        if near(row["vendorCost"], dollars(CLAUDE_CLI_PRICES, fresh, cached, output)):
            r.seen["claude-vendor-cost-not-a-glm-price"].add(where)
    elif aid == "pi":
        text = c.text(f"{base}/agent-output.jsonl")
        ends = [json.loads(line) for line in text.splitlines() if line.startswith('{"type":"agent_end"')]
        usage = [m["usage"] for e in ends for m in e["messages"] if m["role"] == "assistant"]
        raw = tuple(sum(u[k] for u in usage) for k in ("input", "cacheRead", "cacheWrite", "output"))
        r.equal((fresh, cached, created, output), raw, "raw-usage", where, fix)
        r.equal(len(ends), 1, "pi-agent-end", where, fix)
        if "[TRUNCATED_FOR_PUBLIC_REPO]" in text:
            r.seen["pi-transcript-truncated"].add(where)
    if aid in ("pi", "mimo") and row["vendorCost"] == 0:
        r.seen["zero-vendor-cost-means-unknown"].add(where)
    return correct


def check_scenario(c: Corpus, r: Report, s: dict) -> float:
    sid = s["id"]
    task, run = RUNS[sid]
    rows = s["agents"]
    regenerate = "Regenerate the derived field from the agent rows."
    r.equal(s["runId"], run, "run-id", sid, "Point the scenario at its audited run directory.")
    r.equal([a["id"] for a in rows], list(AGENTS), "agent-set", sid, "Each legacy scenario has exactly these six rows, in order.")
    r.check(c.json(f"runs/{run}/metrics.json") == s, "site-vs-metrics", sid, "site-data differs from runs metrics.json",
            "Find which copy changed (git diff) and restore it.")
    for name in ("metrics.json", "metrics.md", "results.md", "task.md", "evidence/baseline-failure.log"):
        r.check(c.read(f"docs/runs/{run}/{name}") == c.read(f"runs/{run}/{name}"), "public-mirror", f"{sid}/{name}",
                "docs/runs copy differs from runs", "Copy the audited runs/ file to docs/runs/.")
    r.check(c.read(f"tasks/{task}/task.md") == c.read(f"runs/{run}/task.md"), "task-text", sid,
            "task.md differs between tasks/ and the run", "Restore the prompt the agents actually received.")
    r.check(c.text(f"tasks/{task}/task.md").strip() in c.text(f"runs/{run}/evidence/prompt.txt"), "prompt-text", sid,
            "recorded prompt does not contain the task text", "Restore evidence/prompt.txt.")
    r.equal(log_outcome(c.text(f"runs/{run}/evidence/baseline-failure.log")), "FAIL", "baseline-not-red", sid,
            "A baseline that does not fail cannot show that the task was broken.")

    corrected = 0.0
    walls = [a["wall"] for a in rows]
    lo, hi = min(walls), max(walls)
    for a in rows:
        where = f"{sid}/{a['id']}"
        check_run_evidence(c, r, sid, a)
        corrected += check_telemetry(c, r, sid, a) or 0
        passed = a["verdict"] == "PASS"
        speed = round(10 * (hi - a["wall"]) / (hi - lo), 2) if hi > lo else 10.0
        want = {"correctness": 40 * passed, "baseline_red": 15, "smoke": 15 * passed,
                "independent_verify": 15 * passed, "agent_exit": 5, "speed": speed}
        ok = r.equal(a["processComponents"], want, "score-components", where, regenerate)
        ok &= r.equal(a["process"], round(sum(want.values())), "score-total", where, regenerate)
        ok &= r.equal(a["patch"], 100 * passed, "patch-score", where, regenerate)
        if ok:
            r.seen["execution-score-is-verdict-plus-speed"].add(where)
        # Rendered tables carry the same numbers as the row.
        tokens = "n/a" if a["tokens"] is None else f"{a['tokens']:,}"
        cost = "n/a" if a["cost"] is None else f"${a['cost']:.6f}"
        head = f"| {a['short']} | {a['verdict']} | {a['wall']:.3f}s |"
        for name, tail in (("results.md", f" {a['agentExit']} | {a['verifyExit']} | {a['patch']} | {a['process']} |"),
                           ("metrics.md", f" {tokens} | {cost} | {a['patch']} | {a['process']} |")):
            r.check(head + tail in c.text(f"runs/{run}/{name}"), "table-row", f"{where}/{name}",
                    "rendered row does not match site-data", "Regenerate the Markdown table.")

    good = [a for a in rows if a["verdict"] == "PASS"]
    r.equal((s["passCount"], s["agentCount"]), (len(good), len(rows)), "scenario-counts", sid, regenerate)
    r.equal(s["fastest"], min(good, key=lambda a: a["wall"])["id"] if good else None, "fastest", sid, regenerate)
    priced = [a for a in good if a["cost"] is not None]
    r.equal(s["cheapest"], min(priced, key=lambda a: a["cost"])["id"] if priced else None, "cheapest", sid, regenerate)
    top = [a["id"] for a in rows if a["process"] == max(x["process"] for x in rows)]
    r.equal(s["processBest"], top[0], "process-best", sid, regenerate)
    if len(top) > 1:
        r.seen["best-execution-tie-hidden"].add(sid)
    if min(rows, key=lambda a: a["wall"])["verdict"] != "PASS":
        r.seen["failed-run-sets-speed-scale"].add(sid)
    return corrected


def check_aggregates(c: Corpus, r: Report, data: dict, corrected: float) -> None:
    rows = [a for s in data["scenarios"] for a in s["agents"]]
    costs = [a["cost"] for a in rows if a["cost"] is not None]
    passes = sum(a["verdict"] == "PASS" for a in rows)
    regenerate = "Recompute the aggregate from the 72 rows."
    want = {"scenarios": len(data["scenarios"]), "agentRuns": len(rows), "passes": passes,
            "passRate": passes / len(rows), "normalizedPublicCost": round(sum(costs), 6),
            "costCoverage": len(costs) / len(rows)}
    for key, value in want.items():
        got = data["kpis"].get(key)
        r.check(near(got, value), f"kpi-{key}", "docs/site-data.json", f"published {got!r}, rows give {value!r}", regenerate)

    r.equal([p["id"] for p in data["agentProfiles"]], list(AGENTS), "profile-set", "agentProfiles", regenerate)
    for p in data["agentProfiles"]:
        mine = [a for a in rows if a["id"] == p["id"]]
        known = [a for a in mine if a["cost"] is not None]
        won = sum(a["verdict"] == "PASS" for a in mine)
        mean = lambda key, group: math.fsum(a[key] for a in group) / len(group) if group else None
        want = {"runs": len(mine), "passes": won, "passRate": won / len(mine) if mine else 0,
                "avgWall": mean("wall", mine), "avgProcess": mean("process", mine), "avgCost": mean("cost", known),
                "totalTokens": sum(a["tokens"] for a in known) if known else None,
                "telemetryCoverage": len(known) / len(mine) if mine else 0}
        # Means are published rounded. Accept either side of an exact tie: float summation
        # differs between Python versions (Claude's mean wall time is exactly 79.7015).
        half_unit = {"avgWall": 0.5e-3, "avgProcess": 0.5e-1, "avgCost": 0.5e-6}
        for key, value in want.items():
            ok = p[key] is None if value is None else near(p[key], value, half_unit.get(key, 0) + 1e-9)
            r.check(ok, f"profile-{key}", p["id"], f"published {p[key]!r}, rows give {value!r}", regenerate)
    r.check(data["latestScenario"] == data["scenarios"][-1], "latest-scenario", "latestScenario",
            "is not a copy of the last scenario", regenerate)
    for model, prices in PRICES.items():
        m = data["pricingBasis"]["models"][model]
        r.equal((m["input_per_mtok"], m["cached_input_per_mtok"], m["output_per_mtok"]), prices, "pricing-basis", model,
                "A legacy price changed; historical costs must keep the prices they were computed with.")

    index = {(s["runId"], a["id"]): a for s in data["scenarios"] for a in s["agents"]}
    folder = "docs/audit/sanitized-telemetry"
    exports = {(e["runId"], e["agentId"]): e for e in c.json(f"{folder}/all-records.json")}
    r.equal(set(exports), set(index), "telemetry-export-set", folder, "Rebuild the sanitized export.")
    manifest = {(e["runId"], e["agent"]): e for e in c.json("docs/audit/telemetry-provenance.json")["records"]}
    r.equal(set(manifest), set(index), "provenance-set", "docs/audit/telemetry-provenance.json", "Rebuild the manifest.")
    for key, a in index.items():
        where = f"{key[0]}/{key[1]}"
        values = (a["tokens"], a["cost"], a.get("vendorCost"), a.get("token_breakdown"))
        e, m = exports.get(key, {}), manifest.get(key, {})
        r.equal(tuple(e.get(k) for k in ("tokens", "cost", "vendorCost", "token_breakdown")), values,
                "telemetry-export", where, "Rebuild the sanitized export from site-data.")
        r.check(c.json(f"{folder}/{key[0]}/{key[1]}.json") == e, "telemetry-export-file", where,
                "per-row export differs from all-records.json", "Rebuild the sanitized export.")
        r.equal(tuple(m.get(k) for k in ("tokens", "normalizedPublicCostUsd", "vendorCostUsd", "token_breakdown")), values,
                "provenance-record", where, "Rebuild the provenance manifest from site-data.")

    summaries = [x for name in (f"{DATE}-all-remaining-suite-summary", f"{DATE}-bb-001-bb-003-current-rerun-summary")
                 for x in c.json(f"runs/{name}.json")["results"]]
    got = {(x["runId"], x["agent"]): (x["verdict"], x["wall"], x["agentExit"], x["verifyExit"]) for x in summaries}
    r.equal({k: (a["verdict"], a["wall"], a["agentExit"], a["verifyExit"]) for k, a in index.items()}, got,
            "suite-summary", "runs/*-summary.json", "Compare site-data with the suite summaries row by row.")
    r.check(len(summaries) == len(index), "suite-summary-count", "runs/*-summary.json",
            f"{len(summaries)} results for {len(index)} rows", "Remove duplicate or restore missing results.")
    r.facts.update({"runs": len(rows), "passes": passes, "published_cost_usd": data["kpis"]["normalizedPublicCost"],
                    "corrected_cost_usd": round(corrected, 6)})


def verify(corpus: Corpus) -> Report:
    r = Report()
    broken = (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError)

    def guard(where, fn, *args):
        try:
            return fn(*args)
        except broken as exc:
            # OSError text may contain an absolute path, so report only the relative one.
            name = str(exc.filename or exc) if isinstance(exc, OSError) else str(exc)
            name = name.replace(str(corpus.root), "").lstrip("/")
            r.problem("unreadable-evidence", where, f"{type(exc).__name__}: {name}",
                      "Restore the missing or malformed file or field.")
            return None

    data = guard("docs/site-data.json", corpus.json, "docs/site-data.json")
    if data is not None:
        def scenarios():
            ids = [s["id"] for s in data["scenarios"]]
            r.equal(ids, list(RUNS), "scenario-set", "docs/site-data.json",
                    "Keep the legacy corpus at BB-001..BB-012; publish new rounds in separate data files.")
            return [s for s in data["scenarios"] if s["id"] in RUNS]
        parts = [guard(s["id"], check_scenario, corpus, r, s) for s in guard("docs/site-data.json", scenarios) or []]
        guard("docs/site-data.json", check_aggregates, corpus, r, data, sum(p or 0 for p in parts))
    for sid in RUNS:
        r.check(guard(sid, digest, corpus, sid) == DIGESTS.get(sid), "evidence-digest", sid,
                "files under runs/ or tasks/ differ from the audited bytes",
                "Run `git status` and `git diff` on those directories. Update DIGESTS only after re-auditing the change.")
    for name, (_, scope) in KNOWN.items():
        extra, gone = sorted(r.seen[name] - scope), sorted(scope - r.seen[name])
        r.check(not extra, "known-defect-spread", name, f"now also affects {', '.join(extra)}",
                "Fix the new rows, or document them before widening KNOWN.")
        r.check(not gone, "known-defect-gone", name, f"no longer observed for {', '.join(gone)}",
                "If this was a deliberate correction, narrow KNOWN and update docs/audit/legacy-reconciliation.md.")
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify the frozen legacy corpus offline.")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1], help="repository root")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--print-digests", action="store_true", help="print current evidence digests and exit")
    args = ap.parse_args(argv)
    corpus = Corpus(args.root.resolve())
    if args.print_digests:
        for sid in RUNS:
            print(f'    "{sid}": "{digest(corpus, sid)}",')
        return 0
    r = verify(corpus)
    if args.json:
        print(json.dumps({"status": "FAIL" if r.problems else "PASS_WITH_KNOWN_DEFECTS", "checks": r.checks, **r.facts,
                          "problems": r.problems,
                          "known_defects": [{"id": k, "summary": KNOWN[k][0], "affected": sorted(v)}
                                            for k, v in r.seen.items() if v]}, indent=2))
        return bool(r.problems)
    for p in r.problems:
        print(f"PROBLEM {p['code']} [{p['where']}]\n  {p['detail']}\n  -> {p['action']}")
    print(f"Known defects in the published data ({sum(bool(v) for v in r.seen.values())}):")
    for name, affected in r.seen.items():
        if affected:
            print(f"  KNOWN {name} ({len(affected)} affected)\n    {KNOWN[name][0]}")
    if r.facts:
        print(f"Runs: {r.facts['passes']}/{r.facts['runs']} PASS. Cost: published ${r.facts['published_cost_usd']}, "
              f"corrected ${r.facts['corrected_cost_usd']} (agy excluded: no telemetry).")
    print(f"{'FAIL' if r.problems else 'PASS WITH KNOWN DEFECTS'}: {r.checks} checks, {len(r.problems)} problems.")
    return bool(r.problems)


if __name__ == "__main__":
    sys.exit(main())
