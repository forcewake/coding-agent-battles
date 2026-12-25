"""Offline regression and mutation tests for the two retrospective extracts."""
import copy
import csv
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_logbook.py"
SPEC = importlib.util.spec_from_file_location("build_logbook", SCRIPT)
book = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(book)


class LogbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.field = book.read_round(book.ROOT, "field-14")
        cls.browser = book.read_round(book.ROOT, "browser-3")

    def snapshot(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return shutil.copytree(book.ROOT, Path(tmp.name) / "copy")

    def test_published_records_and_exports(self):
        self.assertEqual(book.build(book.ROOT, check=True), 95)
        for data, n, checks, critical in [(self.field, 84, 262, 85), (self.browser, 11, 61, 32)]:
            with self.subTest(id=data["id"]):
                self.assertEqual(len(data["attempts"]), n)
                self.assertEqual(sum(len(x["checks"]) for x in data["tasks"].values()), checks)
                self.assertEqual(sum(len(x["critical"]) for x in data["tasks"].values()), critical)

    def test_play_repairs_preserve_first_results_in_csv(self):
        rows = list(csv.DictReader(io.StringIO(book.export_csv(self.browser))))
        self.assertEqual(len(rows), 11)
        attempts = {r["id"]: r for r in rows}
        for lane, repaired in [("hy-high", "15"), ("hy-none", "0")]:
            first = attempts[f"browser-3.play.{lane}.1"]
            second = attempts[f"browser-3.play.{lane}.2"]
            self.assertEqual(first["passed"], "0")
            self.assertEqual(first["critical_failed"], "8")
            self.assertEqual(first["clean"], "False")
            self.assertEqual(second["parent"], first["id"])
            self.assertEqual(second["passed"], repaired)
            self.assertEqual(second["clean"], str(repaired == "15"))

    def test_js_exact_round_trip(self):
        value = [self.field, self.browser, {"title": "</script>\u2028\u2029"}]
        source = book.export_js(value)
        self.assertNotIn("<", source)
        self.assertTrue(source.isascii())
        self.assertTrue(source.startswith("window.LOGBOOK = "))
        self.assertEqual(json.loads(source[len("window.LOGBOOK = "):-2]), value)

    def test_stale_outputs_fail_without_writes_and_rebuild_is_deterministic(self):
        root = self.snapshot()
        for relative in ["data.js", "field-14/attempts.csv", "browser-3/attempts.csv"]:
            with self.subTest(file=relative):
                target = root / relative
                target.write_bytes(b"stale")
                with self.assertRaisesRegex(ValueError, "stale"):
                    book.build(root, check=True)
                self.assertEqual(target.read_bytes(), b"stale")
                book.build(root, check=False)
                self.assertEqual(target.read_bytes(), (book.ROOT / relative).read_bytes())

    def test_attempt_corruption(self):
        sample = next(r for r in self.field["attempts"] if r["failed"])
        key = sample["failed"][0]
        for change in [
            {"id": "different"}, {"parent": sample["id"]}, {"lane": "test"},
            {"attempt": True}, {"attempt": 0}, {"task": "__proto__"}, {"extra": "test"},
            {"ms": 0}, {"calls": -1}, {"tools": True}, {"uncached": 2**53}, {"cached": 1.5},
            {"reasoning": sample["output"] + 1}, {"usd": "0.000000000"},
            {"output": sample["output"] + 1}, {"usd": float(sample["usd"])},
            {"git_summary": 1}, {"outside_launcher": sample["tools"] + 1},
            {"prompt_sha256": "z" * 64}, {"result_sha256": "a" * 63},
            {"failed": [key, key]}, {"failed": ["invented"]}, {"failed": "test"},
        ]:
            with self.subTest(field=next(iter(change))):
                with self.assertRaises(ValueError):
                    book.validate_row(self.field, {**sample, **change})

    def test_repair_must_link_to_own_cell_and_be_predeclared(self):
        repair = next(r for r in self.browser["attempts"] if r["attempt"] == 2)
        for parent in [None, "browser-3.play.ds-high.1", repair["id"]]:
            with self.assertRaisesRegex(ValueError, "wrong parent"):
                book.validate_row(self.browser, {**repair, "parent": parent})
        with self.assertRaisesRegex(ValueError, "undeclared repair"):
            book.validate_row({**self.browser, "repairs": []}, repair)

    def test_malformed_round(self):
        for change in [
            lambda m: m.update({"extra": 1}),
            lambda m: m["lanes"].pop("ds-high"),
            lambda m: m["tasks"].pop("ui"),
            lambda m: m["tasks"]["play"]["critical"].append("invented"),
            lambda m: m["tasks"]["play"].update(checks=[]),
            lambda m: m["lanes"]["hy-high"].update(date="2026-02-31"),
            lambda m: m["lanes"]["hy-high"].update(rates=["0", "nan", "0"]),
            lambda m: m.update(repairs=[]),
        ]:
            data = copy.deepcopy(self.browser)
            data.pop("attempts")
            change(data)
            with self.assertRaises(ValueError):
                book.validate_round("browser-3", data)

    def test_missing_duplicate_and_ambiguous_json(self):
        root = self.snapshot()
        target = root / "browser-3" / "attempts.jsonl"
        lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        for case, message in [
            (lines[1:], "missing attempts"),
            ([line for line in lines if json.loads(line)["attempt"] == 1], "missing attempts"),
            (lines + [lines[0]], "duplicate attempt"),
            (['{"id":"other",' + lines[0][1:]] + lines[1:], "duplicate JSON key"),
        ]:
            with self.subTest(message=message):
                target.write_text("".join(case), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    book.build(root, check=False)

    def test_rebuild_refuses_silently_removed_failure(self):
        root = self.snapshot()
        target = root / "browser-3" / "attempts.jsonl"
        rows = copy.deepcopy(self.browser["attempts"])
        next(r for r in rows if r["failed"])["failed"].pop()
        target.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            book.build(root, check=False)


if __name__ == "__main__":
    unittest.main()
