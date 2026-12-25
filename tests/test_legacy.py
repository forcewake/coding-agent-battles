"""Mutation tests for scripts/verify_legacy.py.

Mutations live in an in-memory overlay, so the corpus is never written to.
Run: python3 -m unittest discover -s tests -p test_legacy.py
"""
import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_legacy.py"
spec = importlib.util.spec_from_file_location("verify_legacy", SCRIPT)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

BASE = v.Corpus(ROOT)
SITE = "docs/site-data.json"


def agent_dir(sid, aid):
    return f"runs/{v.RUNS[sid][1]}/agents/{aid}"


def dump(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def run(overlay):
    return v.verify(v.Corpus(ROOT, overlay, BASE))


def codes(overlay):
    return {p["code"] for p in run(overlay).problems}


def site(change):
    """Mutate site-data only."""
    data = copy.deepcopy(BASE.json(SITE))
    change(data)
    return {SITE: dump(data)}


def row(data, sid, aid):
    scenario = next(s for s in data["scenarios"] if s["id"] == sid)
    return next(a for a in scenario["agents"] if a["id"] == aid)


def everywhere(change):
    """Mutate site-data and both metrics.json copies, as the generator would."""
    data = copy.deepcopy(BASE.json(SITE))
    change(data)
    data["latestScenario"] = data["scenarios"][-1]
    out = {SITE: dump(data)}
    for s in data["scenarios"]:
        out[f"runs/{s['runId']}/metrics.json"] = out[f"docs/runs/{s['runId']}/metrics.json"] = dump(s)
    return out


class Baseline(unittest.TestCase):
    def test_corpus_passes_with_exactly_the_recorded_defects(self):
        r = run({})
        self.assertEqual(r.problems, [])
        self.assertEqual({k: frozenset(x) for k, x in r.seen.items()}, {k: x[1] for k, x in v.KNOWN.items()})

    def test_reconciled_headline_numbers(self):
        self.assertEqual(run({}).facts, {"runs": 72, "passes": 70, "published_cost_usd": 8.174332,
                                         "corrected_cost_usd": 7.571362})


class PublishedDataMutations(unittest.TestCase):
    def assertCaught(self, code, overlay):
        self.assertIn(code, codes(overlay))

    def test_kpis_and_profiles(self):
        for key in BASE.json(SITE)["kpis"]:
            with self.subTest(kpi=key):
                self.assertCaught(f"kpi-{key}", site(lambda d: d["kpis"].__setitem__(key, d["kpis"][key] + 0.01)))
        for key in ("runs", "passes", "passRate", "avgWall", "avgProcess", "avgCost", "totalTokens", "telemetryCoverage"):
            with self.subTest(profile=key):
                def bump(d):
                    d["agentProfiles"][0][key] += 0.2
                self.assertCaught(f"profile-{key}", site(bump))

    def test_winners(self):
        for key, code in (("fastest", "fastest"), ("cheapest", "cheapest"), ("processBest", "process-best")):
            with self.subTest(key):
                self.assertCaught(code, everywhere(lambda d: d["scenarios"][3].__setitem__(key, "codex-cli")))

    def test_single_copy_edit(self):
        self.assertCaught("site-vs-metrics", site(lambda d: d["scenarios"][0].__setitem__("summary", "x")))

    def test_row_edited_in_every_generated_copy(self):
        for key, value, code in (("verdict", "PASS", "row-verdict"), ("wall", 1.0, "row-wall"),
                                 ("agentExit", 1, "row-agentExit"), ("verifyExit", 0, "row-verifyExit"),
                                 ("process", 99, "score-total"), ("patch", 50, "patch-score"),
                                 ("tokens", 5, "agy-telemetry")):
            with self.subTest(key):
                self.assertCaught(code, everywhere(lambda d: row(d, "BB-005", "agy").__setitem__(key, value)))

    def test_cost_edits_for_each_priced_agent(self):
        for aid in v.AGENTS[:-1]:
            with self.subTest(aid):
                def bump(d):
                    row(d, "BB-002", aid)["cost"] += 0.001
                self.assertCaught("cost-arithmetic", everywhere(bump))

    def test_token_edits_against_raw_agent_output(self):
        for aid, code in (("claude-code", "raw-usage"), ("pi", "raw-usage"), ("codex-cli", "codex-log-tokens")):
            with self.subTest(aid):
                def bump(d):
                    a = row(d, "BB-002", aid)
                    a["token_breakdown"]["output"] += 100
                    a["tokens"] += 100
                self.assertCaught(code, everywhere(bump))

    def test_scenario_and_agent_sets(self):
        self.assertCaught("scenario-set", site(lambda d: d["scenarios"].pop()))
        self.assertCaught("scenario-set", site(lambda d: d["scenarios"].append(dict(d["scenarios"][0], id="BB-013"))))
        self.assertCaught("agent-set", everywhere(lambda d: d["scenarios"][0]["agents"].pop()))

    def test_historical_price_change(self):
        self.assertCaught("pricing-basis", site(
            lambda d: d["pricingBasis"]["models"]["gpt-5.5"].__setitem__("output_per_mtok", 20.0)))

    def test_nan_is_rejected(self):
        self.assertCaught("kpi-normalizedPublicCost", site(
            lambda d: d["kpis"].__setitem__("normalizedPublicCost", float("nan"))))


class EvidenceMutations(unittest.TestCase):
    def test_changed_files(self):
        run_dir = f"runs/{v.RUNS['BB-006'][1]}"
        claude = agent_dir("BB-006", "claude-code")
        test_file = f"{claude}/workspace/tests/filter.test.mjs"
        cases = {
            "verdict-vs-log": (f"{claude}/verify.log", BASE.read(f"{claude}/verify.log").replace("ℹ fail 0".encode(), "ℹ fail 1".encode())),
            "patch-mismatch": (f"{claude}/diff.patch", b""),
            "tests-modified": (test_file, BASE.read(test_file) + b"\n"),
            "baseline-not-red": (f"{run_dir}/evidence/baseline-failure.log", b"1 passed in 0.01s\n"),
            "public-mirror": (f"docs/{run_dir}/results.md", b"changed\n"),
            "table-row": (f"{run_dir}/results.md", b"changed\n"),
            "task-text": (f"{run_dir}/task.md", b"easier task\n"),
            "prompt-text": (f"{run_dir}/evidence/prompt.txt", b"other prompt\n"),
            "meta-disagrees": (f"{claude}/agent-meta.txt", BASE.read(f"{claude}/agent-meta.txt").replace(b"wall_seconds=", b"wall_seconds=1")),
            "telemetry-export-file": (f"docs/audit/sanitized-telemetry/{v.RUNS['BB-006'][1]}/pi.json", b"{}\n"),
        }
        for code, (path, data) in cases.items():
            with self.subTest(code):
                self.assertNotEqual(BASE.read(path), data, "mutation had no effect")
                self.assertIn(code, codes({path: data}))

    def test_suite_summary(self):
        path = f"runs/{v.DATE}-all-remaining-suite-summary.json"
        data = copy.deepcopy(BASE.json(path))
        data["results"][0]["wall"] += 1
        self.assertIn("suite-summary", codes({path: dump(data)}))

    def test_missing_or_malformed_evidence_is_reported_without_absolute_paths(self):
        path = agent_dir("BB-004", "mimo") + "/result.json"
        for data in (None, b"{not json", b"{}"):
            with self.subTest(data=data):
                r = run({path: data})
                self.assertIn("unreadable-evidence", {p["code"] for p in r.problems})
                self.assertNotIn(str(ROOT), json.dumps(r.problems))
        with tempfile.TemporaryDirectory() as empty:
            problems = v.verify(v.Corpus(Path(empty).resolve())).problems
            self.assertTrue(problems)
            self.assertNotIn(empty, json.dumps(problems))

    def test_only_the_digest_catches_evidence_no_other_check_reads(self):
        path = agent_dir("BB-004", "mimo") + "/agent.log"
        self.assertEqual(codes({path: BASE.read(path) + b"extra\n"}), {"evidence-digest"})
        self.assertEqual(codes({agent_dir("BB-004", "mimo") + "/new.txt": b""}), {"evidence-digest"})


class KnownDefects(unittest.TestCase):
    def test_correcting_one_row_requires_updating_the_register(self):
        def fix(d):
            a = row(d, "BB-004", "codex-cli")
            a["cost"] = a["vendorCost"]
        found = codes(everywhere(fix))
        self.assertIn("known-defect-gone", found)
        self.assertNotIn("cost-arithmetic", found)

    def test_defect_spreading_to_a_new_row(self):
        self.assertIn("known-defect-spread", codes(everywhere(
            lambda d: row(d, "BB-009", "agy").__setitem__("smoke", True))))

    def test_every_problem_says_what_to_do(self):
        for p in run({SITE: b"{}"}).problems + run(site(lambda d: d["scenarios"].pop())).problems:
            self.assertTrue(p["where"] and p["detail"] and p["action"], p)


class Helpers(unittest.TestCase):
    def test_apply_patch(self):
        head = "diff --git a/f b/f\n--- a/f\n+++ b/f\n"
        self.assertEqual(v.apply_patch({"f": "a\nb\nc\n"}, head + "@@ -1,3 +1,3 @@\n a\n-b\n+B\n c\n"), {"f": "a\nB\nc\n"})
        self.assertEqual(v.apply_patch({"f": "a"}, head + "@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n"), {"f": "b\n"})
        for bad in ("@@ -1 +1 @@\n-z\n+b\n", "@@ -1,2 +1,2 @@\n-a\n+b\n"):
            with self.assertRaises(ValueError):
                v.apply_patch({"f": "a\n"}, head + bad)

    def test_log_outcome(self):
        self.assertEqual(v.log_outcome("1 failed, 1 passed in 0.1s"), "FAIL")
        self.assertEqual(v.log_outcome("2 passed in 0.1s"), "PASS")
        self.assertEqual(v.log_outcome("ℹ pass 2\nℹ fail 0"), "PASS")
        self.assertIsNone(v.log_outcome("[verify_exit_code] 0"))


class CommandLine(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=tempfile.gettempdir())

    def test_success_lists_defects(self):
        p = self.cli("--json")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["status"], "PASS_WITH_KNOWN_DEFECTS")
        self.assertEqual(len(out["known_defects"]), len(v.KNOWN))
        self.assertNotIn(str(ROOT), p.stdout)

    def test_failure_exit_code(self):
        with tempfile.TemporaryDirectory() as empty:
            p = self.cli("--root", empty)
        self.assertEqual(p.returncode, 1)
        self.assertIn("PROBLEM", p.stdout)
        self.assertEqual(p.stderr, "")


if __name__ == "__main__":
    unittest.main()
