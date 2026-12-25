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
    def test_coverage_separates_diagnostic_passes_absence_and_withheld_files(self):
        success = receipt(verdict="pass", passed=2, failed=[], critical_failed=[])
        runs = [record(results={"a": success, "b": None}),
                record(status="protocol", results={"a": success, "b": receipt()}),
                record(status="infrastructure", results={"a": None, "b": None}),
                record(status="disqualified", results={"a": None, "b": None})]
        self.assertEqual(report.coverage_table(runs)[2:], [
            "| Eligible | 1 | 2 | 1 | 1 | 1 | 0 |",
            "| Diagnostic only | 1 | 2 | 2 | 1 | 0 | 0 |",
            "| Infrastructure | 1 | 2 | 0 | 0 | 0 | 2 |",
            "| Disqualified | 1 | 2 | 0 | 0 | 0 | 2 |"])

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
        for bad in (dict(rep=True), dict(status="partial"), dict(elapsed_s=None),
                    dict(elapsed_s=float("inf")), dict(elapsed_s=-1), dict(planned_status="complete"),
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

    def test_original_rule_is_derived_and_never_relaxes_other_exclusions(self):
        self.assertEqual(self.read_slot(elapsed_s=2700)["planned_status"], "complete")
        for state in ("complete", "protocol", "disqualified", "infrastructure"):
            flags = ["order"] if state == "protocol" else []
            late = self.read_slot(status=state, flags=flags, reason="Observation.", elapsed_s=2700.001)
            self.assertEqual(late["status"], state)
            expected = "timeout" if state in ("complete", "protocol") else state
            self.assertEqual(late["planned_status"], expected)
            self.assertEqual(late["flags"], flags)
        with self.assertRaises(ValueError):
            self.read_slot(status="timeout", reason="Exceeded 45 minutes.", elapsed_s=2700.001)

    def test_csv_separates_original_session_timeout_from_execution_errors(self):
        late = self.read_slot(elapsed_s=3400)
        late["results"][KEY] = receipt(error="process timed out", passed=None, failed=[], critical_failed=[])
        late["unsubmitted"] = REST
        data = dict(attempts=[late, self.read_slot()], primary=["one", "two"], configs=[CONFIG],
                    as_of_utc=TIME, tasks=[dict(id=KEY, slug="task", title="Example")])
        rows = list(csv.DictReader(report.export_csv(data).splitlines()))
        self.assertEqual(rows[0]["outcome"], "process timed out")
        self.assertEqual(rows[0]["status"], "complete")
        self.assertEqual(rows[1]["outcome"], "no submission")
        self.assertTrue(all(r["planned_status"] == r["planned_outcome"] == "timeout"
                            for r in rows[:len(hard.TASKS)]))
        self.assertEqual(rows[-1]["planned_outcome"], "no submission")
        self.assertIn("0/6‡", report.markdown(data))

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
        other = record(config="two", planned_status="complete", unsubmitted=REST,
                       results={KEY: error, **dict.fromkeys(REST)})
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
        right["planned_status"] = "timeout"
        self.assertIn("No eligible", report.contrast(data))
        self.assertEqual(report.paired_receipts(data), [])
        del right["planned_status"]
        for status in ("protocol", "infrastructure", "timeout", "missing", "disqualified"):
            with self.subTest(status=status):
                left["status"] = status
                self.assertIn("No eligible", report.contrast(data))


if __name__ == "__main__":
    unittest.main()
