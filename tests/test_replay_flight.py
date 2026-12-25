"""Flight replay uses synthetic trees, trusted controls and a stub grader only."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import replay_flight as replay

battle = replay.battle


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.flight = self.root / "series" / "flight-01"
        self.flight.mkdir(parents=True)
        self.roster("one", "two")
        self.evidence = self.flight / "evidence"
        self.runs = []
        self.enterContext(patch.object(replay, "ROOT", self.root))
        self.enterContext(patch.object(battle, "grade", side_effect=self.grade_control))
        self.enterContext(patch.object(battle.subprocess, "Popen", side_effect=AssertionError("execution")))

    def roster(self, *names):
        (self.flight / "roster.json").write_text(json.dumps({"configs": [{"id": n} for n in names]}))

    def control(self, key, kind):
        task = battle.TASKS[key]
        payload = json.loads((battle.PACK / (task.pack + ".json")).read_bytes())
        expected = payload["tasks"][key]["controls"][kind]
        expected.pop("smoke")
        return expected

    def grade_control(self, task, code):
        self.assertTrue(battle.ISOLATED)
        key = task.slug[:6]
        for kind in ("reference", "near-miss"):
            if code == (task.path / kind / task.editable).read_bytes():
                self.runs.append((key, kind))
                return self.control(key, kind)
        self.fail("unexpected submission bytes")

    def add(self, config="one", rep=1, key="BB-013", kind="reference"):
        task = battle.TASKS[key]
        folder = self.evidence / config / f"r{rep}" / key
        folder.mkdir(parents=True)
        code = (task.path / kind / task.editable).read_bytes()
        (folder / task.editable).write_bytes(code)
        receipt = self.control(key, kind)
        receipt.update(task=key, pack=task.pack, solution_sha256=battle.sha(code),
                       task_sha256=battle.sha(battle.encode(battle.identity(task))))
        (folder / "receipt.json").write_text(json.dumps(receipt))
        return folder

    def cli(self, *args):
        output = StringIO()
        before = battle.ISOLATED
        with redirect_stdout(output), redirect_stderr(output):
            status = replay.main(list(args))
        self.assertIs(battle.ISOLATED, before)
        return status, output.getvalue()

    def test_all_six_tasks_three_repetitions_both_verdicts_evidence_unchanged(self):
        for rep in replay.REPETITIONS:
            for key in replay.TASKS:
                self.add(rep=rep, key=key, kind="near-miss" if rep == 2 else "reference")
        empty_run = self.evidence / "two" / "r1"
        empty_run.mkdir(parents=True)
        (empty_run / "attempt.json").write_bytes(b"{}")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        code, output = self.cli()
        self.assertEqual(code, 0, output)
        self.assertIn("Matched 18, mismatches 0, skipped 18.", output)
        self.assertIn("MATCH one/r2/BB-015 fail", output)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_filters_skip_unselected_pairs_and_reject_unknown_even_if_on_disk(self):
        self.add()
        self.add("two", 2, "BB-018")
        self.add("unlisted", 1)
        code, output = self.cli("--config", "two", "--repetition", "2", "--task", "BB-018")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.runs, [("BB-018", "reference")])
        self.assertEqual(self.cli("--config", "unlisted")[0], 2)
        self.assertEqual(self.cli("--config", "../one")[0], 2)
        self.assertEqual(len(self.runs), 1)
        for ids in [("one", "../two"), ("one", "one")]:
            self.roster(*ids)
            self.assertEqual(self.cli("--config", "one")[0], 2)

    def test_no_pairs_is_an_error_and_ungraded_source_is_skipped(self):
        self.assertEqual(self.cli()[0], 2)
        (self.add() / "receipt.json").unlink()
        status, output = self.cli("--config", "one")
        self.assertEqual(status, 2)
        self.assertIn("SKIP one/r1/BB-013 no receipt", output)
        self.add("two")
        self.assertEqual(self.cli()[0], 0)
        self.assertEqual(len(self.runs), 1)

    def test_receipt_requires_source_and_matching_digests_before_execution(self):
        (self.add() / "ledger.py").unlink()
        (self.add(rep=2) / "ledger.py").write_bytes(b"# changed")
        target = self.add(rep=3) / "receipt.json"
        data = json.loads(target.read_text())
        data["task_sha256"] = "0" * 64
        target.write_text(json.dumps(data))
        code, output = self.cli()
        self.assertEqual(code, 1)
        self.assertIn("mismatches 3", output)
        self.assertFalse(self.runs)

    def test_compare_every_field_with_strict_json_types(self):
        target = self.add(kind="near-miss") / "receipt.json"
        original = json.loads(target.read_text())
        for patch_data in (dict(critical_failed=[]), dict(passed=float(original["passed"])),
                           dict(extra=True), dict(verdict="pass")):
            with self.subTest(patch=patch_data):
                target.write_text(json.dumps(dict(original, **patch_data)))
                self.assertEqual(self.cli()[0], 1)
        target.write_text('{"total": 0, "total": 1}')
        self.assertEqual(self.cli()[0], 1)

    def test_symlinks_in_any_selected_component_and_hardlinks_are_rejected(self):
        target = self.add()
        for path in (target / "receipt.json", target / "ledger.py", target, target.parent,
                     target.parent.parent, self.evidence, self.flight / "roster.json",
                     self.flight, self.flight.parent):
            with self.subTest(path=path):
                original = self.root / "redirect"
                path.rename(original)
                path.symlink_to(original, target_is_directory=original.is_dir())
                self.assertEqual(self.cli()[0], 2)
                path.unlink()
                original.rename(path)
        os.link(target / "ledger.py", self.root / "double")
        self.assertEqual(self.cli()[0], 2)
        self.assertFalse(self.runs)

    def test_exit_one_reproduces_only_the_exact_error_receipt(self):
        path = self.add(key="BB-018") / "receipt.json"
        normal = json.loads(path.read_bytes())
        error = dict(normal, error="process exited 1", verdict="fail", passed=None,
                     failed=[], critical_failed=[])
        path.write_text(json.dumps(error))
        self.assertEqual(self.cli()[0], 1)  # Normal grade cannot match an error receipt.
        for exception, status in [(battle.Invalid("process exited 1"), 0),
                                  (battle.Invalid("process exited 2"), 1),
                                  (battle.Invalid("process timed out"), 1),
                                  (replay.isolate.Unavailable("no isolation"), 2)]:
            with self.subTest(exception=exception), patch.object(battle, "grade", side_effect=exception):
                self.assertEqual(self.cli()[0], status)
        with patch.object(battle, "grade", side_effect=battle.Invalid("process exited 1")):
            for forged in (normal, dict(error, passed=0), dict(error, extra=1),
                           dict(error, failed=["invented"]), dict(error, error="process exited 2")):
                path.write_text(json.dumps(forged))
                self.assertEqual(self.cli()[0], 1)

    def test_sandbox_unavailable_stops_before_execution(self):
        self.add()
        with patch.object(replay.isolate, "command", side_effect=replay.isolate.Unavailable) as deny:
            with patch.object(battle, "grade", side_effect=lambda t, c: battle.run(t, c, b"[]")):
                code, output = self.cli()
        self.assertEqual(code, 2)
        self.assertIn("isolation unavailable", output)
        deny.assert_called_once()
