"""BB-016 correction study. Authored controls and synthetic trees only, never published evidence."""
import ast
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import booking_review as review

battle, isolate, TASK = review.battle, review.isolate, review.TASK
CHECKS = battle.cases(TASK)
EXPECTED = {c["id"]: c["expected"] for c in CHECKS}


def control(kind):
    return (TASK.path / kind / "tests.py").read_bytes()


SENTINEL = b"""

def test_unknown_id_is_not_active(new_calendar):
    cal = new_calendar()
    unknown = object()
    assert cal.cancel(unknown) is False
    assert cal.move(unknown, 1, 2) is False
    assert cal.bookings("a") == []
"""


def receipt(code, statuses):
    return {"pack": TASK.pack, "task": "BB-016", "solution_sha256": battle.sha(code),
            "task_sha256": battle.sha(battle.encode(battle.identity(TASK))),
            **review.score(statuses, CHECKS)}


class Revision(unittest.TestCase):
    def setUp(self):
        self.original = (TASK.path / "judge.py").read_bytes()

    def test_object_is_the_only_difference(self):
        def rules(source):
            tree = ast.parse(source)
            nodes = {n.targets[0].id: n for n in tree.body
                     if isinstance(n, ast.Assign) and n.targets[0].id in ("BANNED_NAMES", "SAFE_NAMES")}
            banned = ast.literal_eval(nodes["BANNED_NAMES"].value)
            safe = ast.literal_eval(nodes["SAFE_NAMES"].value.func.value).split()
            rest = [ast.dump(n) for n in tree.body if n not in nodes.values()]
            return banned, safe, rest
        old, new = rules(self.original), rules(review.revise(self.original))
        self.assertEqual(old[0] - new[0], {"object"})
        self.assertLess(new[0], old[0])
        self.assertEqual([n for n in new[1] if n != "object"], old[1])
        self.assertEqual(new[1].count("object"), 1)
        self.assertEqual(old[2], new[2])

    def test_drift_and_ambiguous_replacements_are_refused(self):
        with self.assertRaisesRegex(battle.Invalid, "frozen judge digest"):
            review.revise(self.original + b"\n")
        with patch.object(review, "REVISED_SHA256", "0" * 64):
            with self.assertRaisesRegex(battle.Invalid, "revised judge digest"):
                review.revise(self.original)
        for old in ("absent from the judge", "import"):
            with patch.object(review, "CHANGES", ((old, "x"),)):
                with self.assertRaisesRegex(battle.Invalid, "exactly once"):
                    review.revise(self.original)

    def test_measure_refuses_to_run_without_isolation(self):
        with patch.object(battle, "ISOLATED", False), patch.object(battle, "run") as run:
            with self.assertRaisesRegex(battle.Invalid, "mandatory"):
                review.measure(TASK, b"", CHECKS)
        run.assert_not_called()


class Tree(unittest.TestCase):
    """A synthetic flight. Subclasses decide whether battle.run is real."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.flight = self.root / "series" / "flight-01"
        self.flight.mkdir(parents=True)
        (self.flight / "roster.json").write_text(json.dumps({"configs": [{"id": "zeta"}, {"id": "alpha"}]}))
        self.enterContext(patch.object(review, "ROOT", self.root))

    def add(self, config, rep, code, statuses):
        folder = self.flight / "evidence" / config / f"r{rep}" / "BB-016"
        folder.mkdir(parents=True)
        (folder / "tests.py").write_bytes(code)
        (folder / "receipt.json").write_text(json.dumps(receipt(code, statuses)))
        return folder

    def cli(self):
        out, err = StringIO(), StringIO()
        previous = battle.ISOLATED
        with redirect_stdout(out), redirect_stderr(err):
            status = review.main([])
        self.assertIs(battle.ISOLATED, previous)
        return status, out.getvalue(), err.getvalue()

    def refused(self, message):
        status, out, err = self.cli()
        self.assertEqual((status, out), (2, ""))
        self.assertIn(message, err)


class Reporting(Tree):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.answer = lambda n, values: values
        self.enterContext(patch.object(battle, "run", side_effect=self.run_stub))
        self.enterContext(patch.object(battle.subprocess, "Popen", side_effect=AssertionError("execution")))

    def run_stub(self, task, code, payload):
        self.assertIs(battle.ISOLATED, True)
        inputs = json.loads(payload)
        self.calls.append((battle.sha((task.path / "judge.py").read_bytes()), inputs))
        by_input = {c["input"]: c["expected"] for c in CHECKS}
        return self.answer(len(self.calls), [by_input[n] for n in inputs])

    def test_shape_order_and_both_judges_in_both_directions(self):
        # Written out of order, with gaps and a folder absent from the roster.
        for config, rep in (("alpha", 1), ("zeta", 3), ("zeta", 1), ("unlisted", 1)):
            self.add(config, rep, b"# suite", EXPECTED)
        status, out, err = self.cli()
        self.assertEqual((status, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(list(data), ["original_judge_sha256", "revised_judge_sha256", "rows"])
        self.assertEqual([(r["config"], r["rep"]) for r in data["rows"]],
                         [("zeta", 1), ("zeta", 3), ("alpha", 1)])
        side = {"passed": 16, "statuses": EXPECTED}
        self.assertEqual(data["rows"][0], {"config": "zeta", "rep": 1, "before": side, "after": side,
                                           "solution_sha256": battle.sha(b"# suite")})
        self.assertEqual(list(data["rows"][0]["before"]["statuses"]), sorted(EXPECTED))
        forward = [c["input"] for c in CHECKS]
        self.assertEqual(self.calls[:4], [(review.ORIGINAL_SHA256, forward),
                                          (review.ORIGINAL_SHA256, forward[::-1]),
                                          (review.REVISED_SHA256, forward),
                                          (review.REVISED_SHA256, forward[::-1])])
        self.assertEqual(self.cli()[1], out)

    def test_original_outcome_must_match_the_receipt(self):
        self.add("zeta", 1, b"# suite", {**EXPECTED, "control-id-map": "rejected"})
        self.refused("zeta/r1/BB-016 receipt mismatch")
        self.assertEqual(len(self.calls), 2)  # The revised judge never ran.

    def test_order_dependence_and_unknown_statuses_are_refused(self):
        self.add("zeta", 1, b"# suite", EXPECTED)
        self.answer = lambda n, v: v if n % 2 else ["crashed", *v[1:]]
        self.refused("depend on input order")
        for bad in ("invented", 1, []):
            self.answer = lambda n, v, bad=bad: [bad, *v[1:]]
            self.refused("bad judge output")

    def test_all_evidence_is_authenticated_before_any_execution(self):
        self.refused("no published pairs")
        self.add("zeta", 1, b"# suite", EXPECTED)
        last = self.add("alpha", 3, b"# suite", EXPECTED)
        (last / "tests.py").write_bytes(b"# changed")
        self.refused("alpha/r3/BB-016 identity mismatch")
        (last / "tests.py").unlink()
        self.refused("not a complete pair")
        (last / "tests.py").symlink_to(self.flight / "roster.json")
        self.refused("Unsafe path")
        (last / "tests.py").unlink()
        (last / "receipt.json").rename(last / "tests.py")
        self.refused("not a complete pair")
        self.assertFalse(self.calls)

    def test_unavailable_sandbox_stops_without_output(self):
        self.add("zeta", 1, b"# suite", EXPECTED)
        with patch.object(battle, "run", side_effect=isolate.Unavailable("none")):
            self.refused("isolation unavailable")


class Isolated(Tree):
    """Real judge runs, always sandboxed. Skipped where no sandbox can be shown to work."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                isolate.command([sys.executable, "-IB", "x.py"], Path(tmp))
            except isolate.Unavailable as exc:
                raise unittest.SkipTest(f"no working sandbox: {exc}") from exc

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(battle, "ISOLATED", True))

    def both(self, code):
        with review.judges() as tasks:
            return [review.measure(task, code, CHECKS) for task in tasks]

    def test_missing_sandbox_is_never_replaced_by_a_plain_run(self):
        self.add("zeta", 1, control("reference"), EXPECTED)
        with patch.object(isolate, "command", side_effect=isolate.Unavailable("none")) as deny, \
                patch.object(battle.subprocess, "Popen", side_effect=AssertionError("execution")):
            self.refused("isolation unavailable")
        deny.assert_called_once()

    def test_unknown_id_sentinel_end_to_end(self):
        code = control("reference") + SENTINEL
        invalid = dict.fromkeys(EXPECTED, "invalid-tests")
        self.add("zeta", 1, code, invalid)
        self.add("alpha", 2, control("reference"), EXPECTED)
        files = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        status, out, err = self.cli()
        self.assertEqual((status, err), (0, ""))
        rescued, unchanged = json.loads(out)["rows"]
        self.assertEqual(rescued["before"], {"passed": 0, "statuses": invalid})
        self.assertEqual(rescued["after"], {"passed": 16, "statuses": EXPECTED})
        self.assertEqual(unchanged["before"], {"passed": 16, "statuses": EXPECTED})
        self.assertEqual(unchanged["after"], unchanged["before"])
        self.assertEqual(files, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_revision_gives_no_credit_for_missed_defects(self):
        weak = control("near-miss")
        before, after = self.both(weak)
        self.assertEqual(before, after)
        result = review.score(before, CHECKS)
        self.assertEqual(result, battle.grade(TASK, weak))
        self.assertLess(result["passed"], 16)
        rejected, rescued = self.both(weak + SENTINEL)
        self.assertEqual(set(rejected.values()), {"invalid-tests"})
        self.assertEqual(rescued, before)

    def test_other_restrictions_still_apply(self):
        for body in ("type(object())", "object.__subclasses__()", "object().__class__", "id(object())",
                     "getattr(object(), 'x')", "'{}'.format(object())", "exec('object()')"):
            with self.subTest(body=body):
                after = self.both(f"def test_x(make):\n    {body}\n".encode())[1]
                self.assertEqual(set(after.values()), {"invalid-tests"})
        for head in ("import os\n", "class Token(object):\n    pass\n"):
            with self.subTest(head=head):
                after = self.both((head + "def test_x(make):\n    object()\n").encode())[1]
                self.assertEqual(set(after.values()), {"invalid-tests"})

    def test_known_gap_class_patterns_read_private_attributes(self):
        """Documented limit, not a feature. The frozen judge has it for its allowed classes."""
        def pattern(value, cls, attribute):
            return (f"def test_x(make):\n    match {value}:\n        case {cls}({attribute}=found):\n"
                    "            assert found is not None\n            return\n    assert False\n").encode()
        old = self.both(pattern("ValueError('x')", "Exception", "__class__"))
        self.assertEqual([s["control-id-map"] for s in old], ["accepted", "accepted"])
        new = self.both(pattern("make()", "object", "__class__"))
        self.assertEqual([s["control-id-map"] for s in new], ["invalid-tests", "accepted"])


if __name__ == "__main__":
    unittest.main()
