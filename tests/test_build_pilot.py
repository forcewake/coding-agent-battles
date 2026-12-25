"""Generate the viewer in a scratch directory with public controls as data only."""
import csv
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_pilot as pilot, booking_review as review

battle = pilot.battle


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


class PilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        original = pilot.ROOT / "series" / "flight-01"
        self.series = self.root / "series" / "flight-01"
        self.out = self.root / "docs" / "pilot"
        self.out.mkdir(parents=True)
        self.series.mkdir(parents=True)
        self.design = pilot.load(original / "design.json")
        self.roster = pilot.load(original / "roster.json")
        self.roster["configs"] = self.roster["configs"][:2]
        self.design["configs"] = self.design["configs"][:3]
        write(self.series / "withdrawn.json", {"routes": [dict(slot=3, status="withdrawn",
              reason="authentication", dispatches=[dict(rep=1, status="infrastructure",
                                                         requested_utc="2026-12-25T14:57Z")])]})
        write(self.series / "snapshot.json", dict(as_of_utc="2026-12-25T18:00Z", reported=1))
        write(self.series / "roster.json", self.roster)
        write(self.series / "design.json", self.design)
        self.enterContext(patch.object(pilot, "ROOT", self.root))
        self.enterContext(patch.object(battle.subprocess, "Popen", side_effect=AssertionError("execution")))
        self.enterContext(patch.object(battle, "grade", side_effect=AssertionError("grading")))
        _, self.catalog = pilot.community.manifests(pilot.community.PACKS)
        self.runs = []
        for config in self.roster["configs"]:
            for rep in pilot.REPS:
                folder = self.series / "evidence" / config["id"] / f"r{rep}"
                folder.mkdir(parents=True)
                write(folder / "attempt.json", dict(
                    config=config["id"], rep=rep, status="missing", elapsed_s=None, reported=None,
                    started_utc=None, flags=[], activity=[], node_startup_error=False,
                    report_source=None, reason="unavailable", unsubmitted=list(pilot.TASKS),
                    unreached=list(pilot.TASKS), smoke_attempts=0))
                self.runs.append(folder)
        self.folder = self.runs[0]
        self.attempt = self.folder / "attempt.json"
        self.amend(self.attempt, status="complete", elapsed_s=0.01, reported="demo-v1",
                   report_source="t3", started_utc="2026-12-25T14:56Z", reason=None, unsubmitted=[], unreached=[], smoke_attempts=6)
        for key in pilot.TASKS:
            pack, task = self.catalog[key]
            folder = self.folder / key
            folder.mkdir()
            kind = "near-miss" if key == "BB-013" else "reference"
            receipt = dict(task["controls"][kind])
            del receipt["smoke"]
            source = (battle.TASKS[key].path / kind / task["edit"]).read_bytes()
            (folder / task["edit"]).write_bytes(source)
            receipt.update(task=key, pack=pack, task_sha256=task["task_sha256"],
                           solution_sha256=battle.sha(source))
            write(folder / "receipt.json", receipt)
        self.receipt = self.folder / "BB-013" / "receipt.json"

        booking = pilot.load(self.folder / "BB-016" / "receipt.json")
        checks = battle.cases(battle.TASKS["BB-016"])
        result = dict(passed=len(checks), statuses={c["id"]: c["expected"] for c in checks})
        self.study_path = self.series / "booking-review.json"
        write(self.study_path, dict(
            original_judge_sha256=review.ORIGINAL_SHA256, revised_judge_sha256=review.REVISED_SHA256,
            rows=[dict(config=self.roster["configs"][0]["id"], rep=1,
                       solution_sha256=booking["solution_sha256"], before=result, after=result)]))

    def test_sensitivity_study_identity_and_inconsistent_statuses(self):
        for field in ("unknown", "different", "count", "identity", "coverage", "hash"):
            study = pilot.load(self.study_path)
            row = study["rows"][0]
            if field == "unknown":
                row["after"]["statuses"]["unexpected"] = "accepted"
            elif field == "different":
                row["before"]["statuses"]["control-linear-scan"] = "rejected"
                row["before"]["passed"] -= 1
            elif field == "count":
                row["after"]["passed"] -= 1
            elif field == "identity":
                row["solution_sha256"] = "b" * 64
            elif field == "coverage":
                study["rows"] = []
            else:
                study["original_judge_sha256"] = "a" * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                pilot.validate_study(pilot.build(), study, self.series)

    def amend(self, path, **changes):
        write(path, dict(pilot.load(path), **changes))

    def cli(self, *args):
        messages = io.StringIO()
        with contextlib.redirect_stdout(messages), contextlib.redirect_stderr(messages):
            return pilot.main(args)

    def test_build_reproducible_escaped_and_check_read_only(self):
        self.amend(self.attempt, reason="A < B")
        self.assertEqual(self.cli("--check"), 2)
        self.assertFalse(list(self.out.iterdir()))
        self.assertEqual(self.cli(), 0)
        data = pilot.load(self.out / "results.json")
        self.assertEqual(data["primary"], self.design["primary"])
        self.assertEqual(data["task_commit"], self.roster["task_commit"])
        self.assertEqual(len(data["attempts"]), 6)
        self.assertEqual(len(data["tasks"]), 6)
        self.assertTrue(all(a["evidence"] and len(a["results"]) == 6 for a in data["attempts"]))
        first = data["attempts"][0]["results"]
        self.assertEqual(first["BB-013"]["verdict"], "fail")
        self.assertTrue(first["BB-013"]["critical_failed"])
        self.assertEqual(first["BB-018"]["verdict"], "pass")
        js = self.out / "data.js"
        before = js.read_bytes()
        self.assertNotIn(b"<", before)
        self.assertEqual(data, json.loads(before.removeprefix(b"window.PILOT = ").removesuffix(b";\n")))
        self.assertEqual(self.cli(), 0)
        self.assertEqual(js.read_bytes(), before)
        self.assertEqual(self.cli("--check"), 0)
        js.write_bytes(b"stale")
        self.assertEqual(self.cli("--check"), 2)
        self.assertEqual(js.read_bytes(), b"stale")

    def test_csv_has_all_cells_and_no_counterfeit_controls(self):
        rows = list(csv.DictReader(io.StringIO(pilot.export_csv(pilot.build()))))
        self.assertEqual(len(rows), 36)
        self.assertEqual(rows[0]["receipt"], "hy-high/r1/BB-013/receipt.json")
        self.assertEqual(rows[8]["position"], "1")
        self.assertEqual(rows[16]["position"], "1")
        self.assertEqual(rows[8]["receipt"], "")
        self.assertEqual(rows[8]["checks_passed"], "")
        self.assertEqual(rows[8]["verdict"], "missing")
        self.assertEqual(rows[8]["outcome_type"], "missing")
        self.assertEqual(rows[0]["outcome_type"], "graded")
        data = pilot.build()
        first = data["attempts"][0]
        first["booking_review"] = dict(invalid_before=True, revised_passed=16, revised_misses=[])
        self.assertEqual(pilot.outcome(first, "BB-016"), "file-rejected")
        self.assertEqual(pilot.outcome(first, "BB-015"), "graded")
        first["results"]["BB-018"].update(verdict="fail", passed=None)
        self.assertEqual(pilot.outcome(first, "BB-018"), "process-exit")
        self.assertIn("1/6 sessions reported", pilot.matrix_markdown(data))
        matrix = pilot.matrix_markdown(data)
        self.assertIn("1 of those files", matrix)
        self.assertIn("Interim snapshot", matrix)
        for table in matrix.split("\n\n"):
            if table.startswith("|"):
                self.assertEqual(len({line.count("|") for line in table.splitlines()}), 1)
        self.amend(self.series / "snapshot.json", reported=3)
        with self.assertRaisesRegex(ValueError, "snapshot coverage"):
            pilot.build()

    def test_partial_gaps_protocol_and_timeout(self):
        for state in ("complete", "protocol", "partial", "infrastructure", "missing", "timeout"):
            with self.subTest(state=state):
                self.amend(self.runs[1] / "attempt.json", status=state, unreached=["BB-013"],
                           started_utc="2026-12-25T15:02Z", flags=["shell-output"] if state=="protocol" else [])
                self.amend(self.series / "snapshot.json", reported=1 if state=="missing" else 2)
                results = pilot.build()["attempts"][1]["results"]
                verdict = "missing" if state in ("partial", "infrastructure", "missing") else "fail"
                self.assertEqual(results["BB-013"]["verdict"], verdict)
                self.assertIsNone(results["BB-013"]["passed"])
                if state == "missing":
                    self.assertTrue(all(r["reason"] == "No session result" for r in results.values()))
                elif state != "timeout":
                    self.assertEqual(results["BB-013"]["reason"], "Not reached")
                    self.assertEqual(results["BB-014"]["reason"], "No submission")
        self.amend(self.attempt, status="protocol", flags=["direct-read"], reason="launcher bypass")
        self.assertEqual(pilot.build()["attempts"][0]["results"]["BB-014"]["verdict"], "pass")
        self.amend(self.attempt, status="timeout", flags=[])
        self.assertEqual(pilot.build()["attempts"][0]["results"]["BB-014"]["verdict"], "fail")

    def test_batch_exit_has_no_per_check_results(self):
        path = self.folder / "BB-018" / "receipt.json"
        receipt = dict(pilot.load(path), error="process exited 1", verdict="fail", passed=None,
                       failed=[], critical_failed=[])
        write(path, receipt)
        result = pilot.build()["attempts"][0]["results"]["BB-018"]
        self.assertEqual(result, dict(reason="Process exited 1 before a complete grade. No per-check results.",
                                      verdict="fail", passed=None, total=receipt["total"],
                                      failed=[], critical_failed=[]))
        for change in (dict(error="process exited 2"), dict(error=None), dict(passed=0),
                       dict(failed=["invented"]), dict(critical_failed=["invented"]),
                       dict(total=float(receipt["total"])), dict(verdict="pass"),
                       dict(extra=1), dict(solution_sha256="b" * 64)):
            with self.subTest(change=change):
                write(path, dict(receipt, **change))
                self.assertEqual(self.cli(), 2)

    def test_receipt_must_be_exact_and_backed_by_file(self):
        good = pilot.load(self.receipt)
        for changes in (dict(task="BB-014"), dict(extra=True), dict(pack="pack-02"), dict(passed=False),
                        dict(verdict="pass"), dict(failed=["unknown"]), dict(critical_failed=[]),
                        dict(solution_sha256="b" * 64), dict(task_sha256="a" * 64)):
            with self.subTest(changes=changes):
                write(self.receipt, dict(good, **changes))
                self.assertEqual(self.cli(), 2)
        write(self.receipt, good)
        (self.receipt.parent / "ledger.py").write_bytes(b"# changed")
        self.assertEqual(self.cli(), 2)
        self.receipt.unlink()
        self.assertEqual(self.cli(), 2)

    def test_attempt_contract_and_privacy(self):
        good = pilot.load(self.attempt)
        for changes in [dict(status="new"), dict(config="other"), dict(rep=True), dict(extra=3),
                        dict(elapsed_s=True), dict(elapsed_s=float("nan")), dict(elapsed_s=-0.1),
                        dict(report_source="unknown"), dict(flags=["direct-read"]), dict(status="protocol"),
                        dict(activity=["untrusted"]), dict(node_startup_error=1), dict(started_utc="2026-99"), dict(smoke_attempts=0.5), dict(status="missing"),
                        dict(unreached=["BB-013"]), dict(unsubmitted=["BB-016"]), dict(reported=1),
                        dict(reason="s" + "k-" + "x" * 28), dict(unsubmitted=["BB-099"])]:
            with self.subTest(changes=changes):
                write(self.attempt, dict(good, **changes))
                self.assertEqual(self.cli(), 2)
        self.assertFalse(list(self.out.iterdir()))

    def test_withdrawn_coverage(self):
        path = self.series / "withdrawn.json"
        route, = pilot.load(path)["routes"]
        self.assertEqual(pilot.build()["withdrawn"], [route])
        for rows in ([], [route, route], [dict(route, slot=1)], [dict(route, dispatches=[])],
                     [dict(route, reason="passed")], [dict(route, solution="x")]):
            write(path, {"routes": rows})
            self.assertEqual(self.cli(), 2)

    def test_design_and_matrix_coverage(self):
        file = self.series / "roster.json"
        first, second = self.roster["configs"]
        for configs in ([first], [first, first], [first, dict(second, slot=1)],
                        [first, dict(second, model="other")], [first, dict(second, id="../entry")]):
            write(file, dict(self.roster, configs=configs))
            self.assertEqual(self.cli(), 2)
        write(file, self.roster)
        extra = self.series / "evidence" / "unexpected"
        extra.mkdir()
        self.assertEqual(self.cli(), 2)
        extra.rmdir()
        self.runs[1].rename(self.root / "removed")
        self.assertEqual(self.cli(), 2)

    def test_reject_links_or_duplicate_keys(self):
        self.receipt.write_text('{"task":"BB-013","task":"BB-013"}')
        self.assertEqual(self.cli(), 2)
        self.receipt.unlink()
        self.receipt.symlink_to(self.attempt)
        self.assertEqual(self.cli(), 2)
        moved = self.root / "elsewhere"
        self.folder.rename(moved)
        self.folder.symlink_to(moved, target_is_directory=True)
        self.assertEqual(self.cli(), 2)
