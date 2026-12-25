"""Offline BB-013 checks for preparation, collection and the grading protocol."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "battle.py"
SPEC = importlib.util.spec_from_file_location("battle", SCRIPT)
battle = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = battle  # Dataclasses resolve deferred annotations by module.
SPEC.loader.exec_module(battle)
TASK = battle.TASKS["BB-013"]


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "work"
        battle.prepare(TASK, self.work)

    def test_only_starter_and_prompt_are_given_to_candidate(self):
        files = {f.name: f.read_bytes() for f in self.work.iterdir()}
        self.assertEqual(set(files), {"ledger.py", "smoke.py", "task.md"})
        self.assertEqual(files["task.md"], (TASK.path / "task.md").read_bytes())
        for name in ("ledger.py", "smoke.py"):
            self.assertEqual(files[name], (TASK.path / "fixture" / name).read_bytes())
        self.assertEqual(battle.submission(TASK, self.work), files["ledger.py"])

    def test_no_overwrite_or_preparation_inside_repository(self):
        submitted = self.work / TASK.editable
        submitted.write_bytes(b"# work in progress")
        with self.assertRaises((battle.Invalid, FileExistsError)):
            battle.prepare(TASK, self.work)
        self.assertEqual(submitted.read_bytes(), b"# work in progress")
        with self.assertRaises(battle.Invalid):
            battle.prepare(TASK, TASK.path / "fixture")

    def test_symlinks_rejected_even_when_contents_match(self):
        alias = self.root / "alias"
        alias.symlink_to(self.work, target_is_directory=True)
        with self.assertRaises(battle.Invalid):
            battle.submission(TASK, alias)
        for name in (TASK.editable, TASK.smoke):
            with self.subTest(file=name):
                target = self.work / name
                original = self.root / name
                target.rename(original)
                target.symlink_to(original)
                with self.assertRaises(battle.Invalid):
                    battle.submission(TASK, self.work)
                target.unlink()
                original.rename(target)

    def test_changed_protected_file_invalidates_even_a_perfect_answer(self):
        reference = (TASK.path / "reference" / TASK.editable).read_bytes()
        (self.work / TASK.editable).write_bytes(reference)
        self.assertEqual(battle.submission(TASK, self.work), reference)
        for name in (TASK.smoke, "task.md"):
            with self.subTest(file=name):
                protected = self.work / name
                original = protected.read_bytes()
                protected.write_bytes(original + b"\n")
                with self.assertRaises(battle.Invalid):
                    battle.submission(TASK, self.work)
                protected.write_bytes(original)

    def test_unexpected_and_missing_files(self):
        (self.work / "helper.py").write_bytes(b"# extra")
        with self.assertRaises(battle.Invalid):
            battle.submission(TASK, self.work)
        (self.work / "helper.py").unlink()
        (self.work / TASK.editable).unlink()
        with self.assertRaises(battle.Invalid):
            battle.submission(TASK, self.work)

    def test_empty_or_oversized_submission(self):
        for body in (b" \n", b" " * battle.MAX_BYTES + b"x"):
            with self.subTest(size=len(body)):
                (self.work / TASK.editable).write_bytes(body)
                with self.assertRaises(battle.Invalid):
                    battle.submission(TASK, self.work)

    def test_receipt_binds_solution_even_if_verdict_stays_the_same(self):
        submitted = self.work / TASK.editable
        reference = (TASK.path / "reference" / TASK.editable).read_bytes()
        submitted.write_bytes(reference)
        first = battle.receipt(TASK, self.work)
        submitted.write_bytes(reference + b"\n# revised\n")
        second = battle.receipt(TASK, self.work)
        self.assertEqual(first["verdict"], "pass")
        self.assertEqual(second["verdict"], first["verdict"])
        self.assertEqual(second["task_sha256"], first["task_sha256"])
        self.assertNotEqual(second["solution_sha256"], first["solution_sha256"])

    def test_grading_does_not_import_or_copy_untrusted_helpers(self):
        # Even ignored workspace files and the caller's import paths stay outside the run.
        ignored = self.work / ".git"
        ignored.mkdir()
        (ignored / "cab_local_helper.py").write_bytes(b"fixture = True\n")
        probe = b"""import importlib.util, pathlib
assert importlib.util.find_spec('cab_local_helper') is None
assert not pathlib.Path('.git').exists()
"""
        reference = (TASK.path / "reference" / TASK.editable).read_bytes()
        (self.work / TASK.editable).write_bytes(probe + reference)
        with patch.dict(os.environ, {"PYTHONPATH": str(ignored)}):
            result = battle.grade(TASK, battle.submission(TASK, self.work))
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["passed"], result["total"])


class ProtocolTests(unittest.TestCase):
    def test_canned_answers_fail_when_inputs_are_reversed(self):
        cases = battle.cases(TASK)
        canned = [c["expected"] for c in cases]
        code = f"print({json.dumps(canned)!r})".encode()
        result = battle.grade(TASK, code)
        self.assertEqual(result["verdict"], "fail")
        failed = sorted(c["id"] for c, value in zip(cases, reversed(canned)) if c["expected"] != value)
        self.assertEqual(result["failed"], failed)
        self.assertEqual(result["passed"], len(cases) - len(failed))

    def test_false_does_not_pass_for_zero(self):
        cases = battle.cases(TASK)
        target = next(c for c in cases if c["id"] == "same-time-arrival-order")
        stock = target["expected"][1]["stock"]["mug"]
        self.assertEqual(stock[0], 0)
        stock[0] = False  # Python equality alone would accept this as zero.
        # Answer in input order so the type change is the only defect in both batches.
        table = {json.dumps(c["input"], sort_keys=True): c["expected"] for c in cases}
        code = (
            "import json, sys\n"
            f"table = {table!r}\n"
            "json.dump([table[json.dumps(x, sort_keys=True)] for x in json.load(sys.stdin)], sys.stdout)\n"
        ).encode()
        result = battle.grade(TASK, code)
        self.assertEqual(result["failed"], [target["id"]])
        self.assertEqual(result["critical_failed"], [target["id"]])
        self.assertEqual(result["passed"], len(cases) - 1)

    def test_invalid_result_streams_are_distinct_from_failed_checks(self):
        for output in ('[{"k":0,"k":1}]', "[NaN]", "[1e999]", "[", "[]\n[]", "{}", "[]"):
            reason = "wrong result shape" if output in ("{}", "[]") else "invalid JSON"
            with self.subTest(output=output), self.assertRaisesRegex(battle.Invalid, reason):
                battle.grade(TASK, f"print({output!r})".encode())

    def test_process_failure_even_with_valid_json(self):
        with self.assertRaisesRegex(battle.Invalid, "process exited"):
            battle.grade(TASK, b"print('[]')\nraise SystemExit(2)\n")


if __name__ == "__main__":
    unittest.main()
