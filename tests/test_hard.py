"""Pack 03 validation uses authored programs only, never submissions from the archive."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import battle, build_hard as report, hard


class HardTests(unittest.TestCase):
    def test_design(self):
        plan = json.loads((report.SERIES / "design.json").read_text())
        self.assertEqual(plan["configs"], report.pilot.load(report.SERIES.parent / "flight-01/roster.json")["configs"])
        self.assertEqual(plan["primary"], ["mai", "mai-fast"])
        ids = [k[-2:] for k in hard.TASKS]
        self.assertEqual(plan["orders"], [ids[i:] + ids[:i] for i in [0, 2, 4]])
        self.assertEqual(len(plan["configs"]), 21)

    def test_controls(self):
        # Runs only the fixed source, weak solution and reference in the trusted checkout.
        with patch.object(battle, "ISOLATED", False):
            hard.self_test()

    def test_error_is_not_a_check_count(self):
        key = "BB-019"
        task = hard.TASKS[key]
        item = report.pilot.load(hard.PACK)["tasks"][key]
        with tempfile.TemporaryDirectory() as tmp, patch.object(battle, "ISOLATED", True):
            path = Path(tmp) / "attempt"
            battle.prepare(task, path)
            code = (path / task.editable).read_bytes()
            for reason in ("process exited 1", "invalid JSON", "process timed out"):
                with patch.object(battle, "grade", side_effect=battle.Invalid(reason)):
                    result = hard.receipt(task, path)
                    self.assertIsNone(result["passed"])
                    report.validate(result, key, item, code)
                    with self.assertRaises(ValueError):
                        report.validate(dict(result, passed=0), key, item, code)
                    with self.assertRaises(ValueError):
                        report.validate(result, key, item, code + b"\n")
            with patch.object(battle, "grade", side_effect=OSError("sandbox")):
                with self.assertRaises(OSError):
                    hard.receipt(task, path)
            (path / "task.md").write_text("different")
            with self.assertRaisesRegex(ValueError, "changed protected"):
                hard.receipt(task, path)

    def test_replay_needs_isolation_and_matching_hash(self):
        t = hard.TASKS["BB-020"]
        with patch.object(battle, "ISOLATED", False), patch.object(battle, "run", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "isolation"):
                hard.receipt(t, t.path)
            with self.assertRaisesRegex(ValueError, "digests"):
                hard.reproduce(t, b"wrong", {})

    def test_paired_coverage(self):
        data = {"primary": ["one", "two"], "attempts": [
            {"rep": 1, "config": key, "status": "complete",
             "results": {i: {"verdict": "pass" if bit else "fail"} for i, bit in enumerate(bits)}}
            for key, bits in (("one", [0, 1, 0, 1, 0, 1]), ("two", [0, 1, 1, 0, 1, 0]))]}
        self.assertIn("Both passed 1. Only MAI Code 2 passed 2. Only Flash passed 2.", report.contrast(data))
        data["attempts"][1]["status"] = "protocol"
        self.assertIn("No eligible", report.contrast(data))
        self.assertEqual(report.outcome(data["attempts"][0], None), "no submission")
        self.assertEqual(report.outcome({"status": "infrastructure"}, None), "infrastructure")


if __name__ == "__main__":
    unittest.main()
