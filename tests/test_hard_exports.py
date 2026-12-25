"""Flight 02 reporting with synthetic slots only. Never open or execute archived answers."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from scripts import battle, build_hard as report, hard


KEY, *REST = hard.TASKS
CODE = b"synthetic answer"
TASK = dict(task_sha256="a" * 64, checks=[dict(id="first", critical=True), dict(id="last", critical=False)])
CONFIG = dict(id="one", name="Test", model="model", harness="client")
TIME = "2026-12-25T10:00Z"


def record(**changes):
    a = dict(config="one", rep=1, status="complete", elapsed_s=2700, started_utc=TIME,
             reported=None, report_source=None, reason=None, flags=[], activity=[],
             smoke_attempts=0, node_startup_error=False, unsubmitted=list(hard.TASKS), unreached=[])
    return a | changes


def receipt(**changes):
    return dict(task=KEY, pack="pack-03", task_sha256=TASK["task_sha256"], solution_sha256=battle.sha(CODE),
                verdict="fail", passed=1, total=2, failed=["first"], critical_failed=["first"]) | changes


class ExportTests(unittest.TestCase):
    def test_primary_table_links_only_to_scored_submissions(self):
        left = record(results={KEY: receipt()})
        right = record(config="two", results={KEY: None})
        data = {"primary": ["one", "two"], "tasks": [{"title": "test", "id": KEY}],
                "attempts": [right, left]}
        row = report.paired_receipts(data)[2]
        self.assertIn(f"[Fail (1/2)](../../series/flight-02/evidence/one/r1/{KEY}/receipt.json)", row)
        self.assertTrue(row.endswith("| No submission |"))
        left["status"] = "protocol"
        self.assertEqual(report.paired_receipts(data), [])

    def read_slot(self, **changes):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "attempt.json").write_text(json.dumps(record(**changes)))
            return report.attempt(path, CONFIG, 1, dict.fromkeys(hard.TASKS, TASK))

    def test_bad_attempt_metadata(self):
        for bad in (dict(rep=True), dict(status="partial"), dict(elapsed_s=2700.1),
                    dict(reported="other", report_source="t3"), dict(reported="model"),
                    dict(flags=["smoke-skipped"]), dict(status="timeout", elapsed_s=2800)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read_slot(**bad)

    def test_missing_requires_reason_and_no_session_observations(self):
        missing = dict(status="missing", reason="No session", started_utc=None, elapsed_s=None)
        self.assertEqual(self.read_slot(**missing)["results"], dict.fromkeys(hard.TASKS))
        for bad in (dict(reason=None), dict(started_utc=TIME), dict(elapsed_s=0), dict(activity=["t3"]),
                    dict(smoke_attempts=1), dict(node_startup_error=True),
                    dict(reported="model", report_source="t3")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read_slot(**(missing | bad))

    def test_session_timeout_requires_overrun_and_no_partial_grades(self):
        timeout = dict(status="timeout", reason="Exceeded 45 minutes.", elapsed_s=2700.001)
        late = self.read_slot(**timeout)
        self.assertEqual(late["results"], dict.fromkeys(hard.TASKS))
        self.assertEqual(report.outcome(late, None), "timeout")
        self.assertEqual(self.read_slot(elapsed_s=2700)["status"], "complete")
        for bad in (dict(elapsed_s=None), dict(elapsed_s=2700), dict(elapsed_s=2699),
                    dict(unsubmitted=REST), dict(reason=None)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read_slot(**(timeout | bad))

    def test_disqualification_withholds_every_file_and_does_not_count_as_failure(self):
        dq = dict(status="disqualified", reason="Replaced the launcher.")
        rejected = self.read_slot(**dq)
        self.assertEqual(rejected["results"], dict.fromkeys(hard.TASKS))
        for bad in (dict(reason=None), dict(unsubmitted=REST), dict(flags=["direct-edit"])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read_slot(**(dq | bad))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "attempt.json").write_text(json.dumps(record(**dq)))
            (path / KEY).mkdir()
            with self.assertRaisesRegex(ValueError, "unexpected entries"):
                report.attempt(path, CONFIG, 1, dict.fromkeys(hard.TASKS, TASK))
        data = dict(attempts=[rejected], primary=["one", "two"], configs=[CONFIG], as_of_utc=TIME,
                    tasks=[dict(id=KEY, slug="task", title="Example")])
        rows = list(csv.DictReader(report.export_csv(data).splitlines()))
        self.assertEqual(len(rows), len(hard.TASKS))
        self.assertTrue(all(r["outcome"] == "disqualified" and not r["submission_sha256"] for r in rows))
        page = report.markdown(data)
        self.assertIn("1 disqualified", page)
        self.assertIn(dq["reason"], page)
        self.assertIn("| 0 | 0 | 0 | 0 | 1 |", page)

    def test_receipt_must_describe_the_exact_checks_and_answer(self):
        report.validate(receipt(), KEY, TASK, CODE)
        for bad in (dict(task=REST[0]), dict(task_sha256="b" * 64), dict(solution_sha256="b" * 64),
                    dict(failed=["unknown"]), dict(failed=["first", "first"]), dict(critical_failed=[]),
                    dict(passed=True), dict(verdict="pass"), dict(error="invalid JSON")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report.validate(receipt(**bad), KEY, TASK, CODE)

    def test_process_failures_require_an_actual_error(self):
        r = receipt(passed=None, failed=[], critical_failed=[])
        report.validate(dict(r, error="process exited -9"), KEY, TASK, CODE)
        for message in ("process exited 0", "process exited 01", "process exited 999", "unknown", None):
            with self.subTest(message=message), self.assertRaises(ValueError):
                report.validate(dict(r, error=message), KEY, TASK, CODE)

    def test_missing_and_no_answer_are_separate_from_batch_errors(self):
        complete = self.read_slot()
        missing = self.read_slot(status="missing", reason="No session", started_utc=None, elapsed_s=None)
        error = receipt(error="invalid JSON", passed=None, failed=[], critical_failed=[])
        other = record(config="two", unsubmitted=REST, results={KEY: error, **dict.fromkeys(REST)})
        data = dict(attempts=[complete, dict(missing, rep=2), other], primary=["one", "two"],
                    configs=[CONFIG, dict(CONFIG, id="two")], as_of_utc=TIME,
                    tasks=[dict(id=KEY, slug="task", title="Example")])
        rows = list(csv.DictReader(report.export_csv(data).splitlines()))
        self.assertEqual(len(rows), 3 * len(hard.TASKS))
        first = [r for r in rows if r["task"] == KEY]
        self.assertEqual([r["outcome"] for r in first], ["no submission", "missing", "invalid JSON"])
        self.assertEqual([(r["passed"], r["total"]) for r in first], [("", ""), ("", ""), ("", "2")])
        page = report.markdown(data)
        self.assertIn("2/3 sessions reported", page)
        self.assertIn("| 0 | 0 | 1 | 1 | 1 |", page)

    def test_pair_by_task_id_and_never_promote_reruns(self):
        passed = receipt(verdict="pass", passed=2, failed=[], critical_failed=[])
        keys = list(hard.TASKS)
        left = record(results=dict(zip(keys, [passed, passed, passed, passed, None, None])))
        right = record(config="two", results=dict(zip(reversed(keys), [None, passed, None, None, passed, passed])))
        data = dict(primary=["one", "two"], attempts=[dict(left, rep=2), right])
        self.assertIn("No eligible", report.contrast(data))
        data["attempts"].append(left)
        self.assertIn("Both passed 2. Only MAI Code 2 passed 2. Only Flash passed 1. Neither passed 1.",
                      report.contrast(data))
        for status in ("protocol", "infrastructure", "timeout", "missing", "disqualified"):
            with self.subTest(status=status):
                left["status"] = status
                self.assertIn("No eligible", report.contrast(data))


if __name__ == "__main__":
    unittest.main()
