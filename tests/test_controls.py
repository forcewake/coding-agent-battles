"""Cross-check SQL expectations with a bounded, per-second model and test CLI receipts."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from scripts import battle


def seconds(case):
    def covered(intervals, service, t):
        return any(s == service and a <= t and (b is None or t < b) for s,a,b in intervals)
    return [[service, sum(covered(case["outages"], service, t) and
                           not covered(case["maintenance"], service, t)
                           for t in range(*case["period"]))]
            for service in sorted(case["services"])]


class Calibration(unittest.TestCase):
    def test_sql_agrees_with_a_clock_for_each_second(self):
        rng = random.Random(202612)
        task = battle.TASKS["BB-015"]
        def intervals():
            rows = []
            for _ in range(rng.randrange(16)):
                start = rng.randrange(0,40)
                rows.append([rng.randrange(1,4), start,
                             None if rng.random() < 0.1 else start + rng.randrange(1,31)])
            return rows
        inputs = [dict(services=[3,1,2], outages=intervals(), maintenance=intervals(), period=[10,40])
                  for _ in range(150)]
        expected = list(map(seconds, inputs))
        for kind, matches in [("reference", True), ("near-miss", False)]:
            code = (task.path / kind / task.editable).read_bytes()
            result = battle.run(task,code,battle.encode(inputs))
            self.assertEqual(expected == result, matches, kind)

    def test_tests_that_always_fail_get_no_mutant_credit(self):
        task = battle.TASKS["BB-016"]
        for code in (b"def test_any(make):\n    assert False\n", b"# empty\n",
                     b"def test_any(make):\n    return 1 / 0\n"):
            with self.subTest(code=code):
                self.assertEqual(battle.grade(task,code)["passed"],0)

    def test_failure_is_reproducible_but_not_convertible_to_pass(self):
        def cli(*args):
            return subprocess.run([sys.executable,"-IB",battle.__file__,*args],capture_output=True,timeout=20)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)/"candidate"
            report = Path(tmp)/"result.json"
            key = "BB-013"
            self.assertEqual(cli("prepare",key,directory).returncode,0)
            failed = cli("grade",key,directory)
            self.assertEqual(failed.returncode,1)
            report.write_bytes(failed.stdout)
            self.assertEqual(cli("replay",key,directory,report).returncode,0)
            edited = {**json.loads(failed.stdout),"verdict":"pass"}
            report.write_text(json.dumps(edited))
            self.assertEqual(cli("replay",key,directory,report).returncode,2)
            report.write_bytes(failed.stdout)
            ledger = directory/"ledger.py"
            ledger.write_bytes(ledger.read_bytes()+b"\n")
            self.assertEqual(cli("replay",key,directory,report).returncode,2)


class NegativeControls(unittest.TestCase):
    """Two more smoke-green but defective submissions for each exercise."""

    def check_miss(self, task, code, check):
        self.assertTrue(battle.run(task, code, b"", smoke=True))
        result = battle.grade(task, code)
        self.assertIn(check, result["critical_failed"])

    def test_plausible_regressions_pass_smoke_and_fail_named_checks(self):
        changes = [
            ("BB-013", 'key = event["warehouse"], event["id"]', 'key = event["id"]',
             "warehouse-local-identity-and-holds"),
            ("BB-013", 'any(order[sku] < qty', 'any(held[sku] < qty',
             "cannot-borrow-another-orders-hold"),
            ("BB-014", 'selected: selected ?? merged', 'selected: merged',
             "overlapping-pages-and-selection"),
            ("BB-014", 'start(state, requests.at(-1).page) : state', 'start(state, 1) : state',
             "retry-same-page-new-request"),
            ("BB-015", "MIN(COALESCE(ends_at, :period_end), :period_end)",
             "COALESCE(ends_at, :period_end)", "clip-across-edges"),
            ("BB-015", "FROM maintenance", "FROM maintenance WHERE ends_at IS NOT NULL",
             "ongoing-incidents-and-work"),
            ("BB-017", "used.clear();", "", "reset-releases-every-anchor"),
            ("BB-017", "used.add(anchor.toLowerCase());", "used.add(anchor);",
             "case-insensitive-collision"),
            ("BB-018", "positions = positions[slice(*triple)]",
             "positions = positions[slice(triple[0], None if triple[1] == -1 else triple[1], triple[2])]",
             "explicit-minus-one-stop"),
            ("BB-018", 'for triple in request["slices"]:', 'for triple in request["slices"][:1]:',
             "double-reverse-nonaligned"),
        ]
        for key, before, after, check in changes:
            with self.subTest(key=key, check=check):
                task = battle.TASKS[key]
                source = (task.path / "reference" / task.editable).read_text()
                self.assertEqual(source.count(before), 1)
                self.check_miss(task, source.replace(before, after).encode(), check)

    def test_empty_assertions_and_assumed_booking_ids(self):
        task = battle.TASKS["BB-016"]
        self.check_miss(task, b"def test_any(make):\n    pass\n",
                        "mutant-touching-bookings-conflict")
        self.check_miss(task, b"def test_id(make):\n    assert make().book('a', 1, 2) == 1\n",
                        "control-sorted-index")

    def test_exception_on_a_mutant_overrides_another_tests_assertion(self):
        task = battle.TASKS["BB-016"]
        code = b"""
def back_to_back(make):
    cal = make()
    cal.book("a", 1, 2)
    return cal.book("a", 2, 3)

def test_reject(make):
    assert back_to_back(make) is not None

def test_crash(make):
    if back_to_back(make) is None:
        raise RuntimeError()
"""
        self.assertEqual(battle.run(task, code, b"[4, 10]"), ["accepted", "crashed"])
