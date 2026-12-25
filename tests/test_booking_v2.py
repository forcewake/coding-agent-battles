"""BB-016.1. Authored controls only, never published or participant code."""
import ast
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import booking_v2 as v2

battle, isolate, TASK = v2.battle, v2.isolate, v2.TASK
CHECKS = battle.cases(TASK)
EXPECTED = {c["id"]: c["expected"] for c in CHECKS}
REFERENCE = (TASK.path / "reference/tests.py").read_bytes()
SENTINEL = b"""

def test_unknown_id_is_not_active(new_calendar):
    cal = new_calendar()
    assert cal.cancel(object()) is False
    assert cal.move(object(), 1, 2) is False
"""
REFUSED = {
    "import os": "import of os",
    "from . import x": "import of .",
    "from collections import _sys": "private import _sys",
    "from collections.abc import sys as other": "restricted import sys",
    "from collections import *": "restricted import *",
    "x = module.sys": "attribute .sys",
    "x = iterator.gi_frame": "attribute .gi_frame",
    "x = job.cr_frame": "attribute .cr_frame",
    "x = stream.ag_frame": "attribute .ag_frame",
    "class A: pass": "class definition",
    "match 1:\n    case int(): pass": "class pattern",
    "match 1:\n    case [object(__class__=x)]: pass": "class pattern",
    "x = (1).__class__": "attribute .__class__",
    "x = '{}'.format(1)": "attribute .format",
    "x = '{}'.format_map({})": "attribute .format_map",
    "x = __name__": "name __name__",
    "x = type": "name type",
}
ALLOWED = """
import collections.abc
from functools import reduce as _reduce
def test_x(new_calendar):
    match (1, {"k": None}):
        case [1 | 2 as n, {"k": None, **rest}] if not rest:
            assert f"{n}" == "1" and object() != object()
        case _:
            assert False
"""


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.ws = self.root / "ws"
        self.assertEqual(self.cli("prepare", self.ws)[0], 0)

    def cli(self, *args):
        out, err = StringIO(), StringIO()
        previous = battle.ISOLATED
        with redirect_stdout(out), redirect_stderr(err):
            status = v2.main([str(a) for a in args])
        self.assertIs(battle.ISOLATED, previous)
        return status, out.getvalue(), err.getvalue()

    def refused(self, message, *args):
        status, out, err = self.cli(*args)
        self.assertEqual((status, out), (2, ""))
        self.assertIn(message, err)

    def write(self, code):
        (self.ws / "tests.py").write_bytes(code if isinstance(code, bytes) else code.encode())


class Static(Workspace):
    """No submission is executed here."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(battle.subprocess, "Popen", side_effect=AssertionError("execution")))

    def test_workspace_holds_no_judge_and_the_brief_names_every_rule(self):
        self.assertEqual({p.name for p in self.ws.iterdir()}, {"booking.py", "smoke.py", "task.md", "tests.py"})
        shown = "".join(p.read_text() for p in self.ws.iterdir())
        for secret in ("mutant", "CONTROLS", "VARIANTS", "TouchingConflicts", "SortedIndex", *EXPECTED):
            self.assertNotIn(secret, shown)
        rules = {}
        with v2.staged() as task:
            source = (task.path / "judge.py").read_text()
        exec(source.split(v2.RULES_START)[1].split(v2.RULES_END)[0], rules)
        smoke = {"__name__": "smoke"}
        exec((self.ws / "smoke.py").read_text(), smoke)
        brief = (self.ws / "task.md").read_text()
        self.assertIn(smoke["RULES"], brief)
        self.assertIn("5 seconds per build and 30 seconds", brief)
        for name in (*rules["SAFE_NAMES"], *rules["BANNED_NAMES"], *rules["BANNED_ATTRS"],
                     *rules["ALLOWED_IMPORTS"], "print"):
            self.assertIn(f"`{name}`", smoke["RULES"])
        self.assertIn("object", rules["SAFE_NAMES"])
        for code, reason in REFUSED.items():
            with self.subTest(code=code):
                self.assertIn(reason, " ".join(smoke["violations"](ast.parse(code))))
        self.assertEqual(smoke["violations"](ast.parse(ALLOWED)), [])

    def test_drift_is_refused(self):
        with patch.object(v2, "REPORT", v2.REPORT + b"\n"):
            self.refused("revision drift", "prepare", self.root / "new")
        with patch.object(battle, "identity", return_value={}):
            self.refused("pack drift", "grade", self.ws)
        (self.ws / "smoke.py").write_text("pass\n")
        self.refused("changed protected file smoke.py", "grade", self.ws)

    def test_unsafe_paths_are_refused(self):
        self.refused("File exists", "prepare", self.ws)
        self.refused("outside the repository", "prepare", battle.ROOT / "ws")
        (self.root / "repo").symlink_to(battle.ROOT)
        self.refused("outside the repository", "prepare", self.root / "repo" / "ws")
        (self.root / "link").symlink_to(self.ws)
        self.refused("Cannot grade", "grade", self.root / "link")
        extra = self.ws / "notes.txt"
        extra.write_text("x")
        self.refused("unexpected workspace files", "smoke", self.ws)
        extra.unlink()
        real = self.root / "real.py"
        (self.ws / "tests.py").rename(real)
        self.refused("missing or unexpected", "grade", self.ws)
        (self.ws / "tests.py").symlink_to(real)
        self.refused("Cannot grade", "grade", self.ws)
        (self.ws / "tests.py").unlink()
        os.link(real, self.ws / "tests.py")
        self.refused("unsafe evidence file", "grade", self.ws)

    def test_foreign_and_linked_receipts_are_refused_before_execution(self):
        path = self.root / "receipt.json"
        self.refused("missing receipt", "replay", self.ws, path)
        good = v2.known((self.ws / "tests.py").read_bytes())
        self.assertEqual(good["runtime"]["platform"], sys.platform)
        for bad in ([], {**good, "runtime": {}}, {**good, "task": "BB-016"}, {**good, "revision_sha256": "0" * 64}):
            path.write_text(json.dumps(bad))
            self.refused("receipt identity mismatch", "replay", self.ws, path)
        (self.root / "alias.json").symlink_to(path)
        self.refused("Cannot replay", "replay", self.ws, self.root / "alias.json")

    def test_missing_sandbox_never_falls_back(self):
        with patch.object(isolate, "command", side_effect=isolate.Unavailable("none")):
            for action in ("smoke", "grade"):
                self.refused("isolation unavailable", action, self.ws)


class Isolated(Workspace):
    """Real runs, always sandboxed. Skipped where no sandbox can be shown to work."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                isolate.command([sys.executable, "-IB", "x.py"], Path(tmp))
            except isolate.Unavailable as exc:
                raise unittest.SkipTest(f"no working sandbox: {exc}") from exc

    def grade(self, code):
        self.write(code)
        status, out, err = self.cli("grade", self.ws)
        self.assertEqual(err, "")
        return status, json.loads(out)

    def test_reference_with_sentinel_passes_and_replays(self):
        status, result = self.grade(REFERENCE + SENTINEL)
        self.assertEqual((status, result["passed"], result["statuses"]), (0, 16, EXPECTED))
        self.assertEqual((result["task"], result["revision_sha256"]), ("BB-016.1", v2.REVISION_SHA256))
        path = self.root / "receipt.json"
        path.write_text(json.dumps(result))
        self.assertEqual(self.cli("replay", self.ws, path)[0], 0)
        path.write_text(json.dumps({**result, "passed": 15}))
        self.refused("does not match replay", "replay", self.ws, path)

    def test_near_miss_keeps_its_score(self):
        weak = (TASK.path / "near-miss/tests.py").read_bytes()
        with patch.object(battle, "ISOLATED", True):
            before = battle.grade(TASK, weak)
        status, result = self.grade(weak + SENTINEL)
        self.assertEqual(status, 1)
        self.assertEqual({k: result[k] for k in before}, before)

    def test_judge_refuses_private_access_through_patterns_and_imports(self):
        for code in ("match object():\n        case object(__class__=x): pass", "from collections import _sys",
                     "from collections.abc import sys as other", "x = gen.gi_frame"):
            status, result = self.grade(f"def test_x(make):\n    {code}\n")
            self.assertEqual((status, set(result["statuses"].values())), (1, {"invalid-tests"}))

    def test_non_utf8_suite_is_refused_before_execution(self):
        self.write(bytes([255]))
        self.assertEqual(self.cli("smoke", self.ws)[0], 1)
        status, result = self.grade(bytes([255]))
        self.assertEqual((status, set(result["statuses"].values())), (1, {"invalid-tests"}))

    def test_smoke_feedback(self):
        self.write(REFERENCE + SENTINEL)
        self.assertEqual(self.cli("smoke", self.ws)[0], 0)
        self.write(ALLOWED)
        self.assertEqual(self.cli("smoke", self.ws)[0], 0)
        cases = {"class A: pass\nraise SystemExit": "line 1: class definition",
                 "def test_x(make):\n    bytes()": "test_x line 2: NameError",
                 "def broken(": "does not parse", "x = 1": "no test_* function"}
        for code, message in cases.items():
            with self.subTest(code=code):
                self.write(code)
                status, out, err = self.cli("smoke", self.ws)
                self.assertEqual((status, err), (1, ""))
                self.assertIn(message, out)
                self.assertIn("Only these builtins exist", out)


if __name__ == "__main__":
    unittest.main()
