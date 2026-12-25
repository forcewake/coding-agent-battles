"""Tests for scripts/check_public_data.py.

Run from the repository root:

    python3 -m unittest discover -s tests

Sensitive-looking samples are assembled from fragments at run time, so this
file contains no literal that resembles a real address, credential or
identifier, and does not trip secret scanners itself.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "check_public_data", REPO_ROOT / "scripts" / "check_public_data.py"
)
cpd = importlib.util.module_from_spec(_SPEC)
sys.modules["check_public_data"] = cpd
_SPEC.loader.exec_module(cpd)

AT = "@"
SLASH = "/"

# rule id -> a line that must trigger it
SAMPLES = {
    "email-address": "contact: someone.name" + AT + "mailhost" + ".com",
    "ip-address": "host " + ".".join(["203", "0", "113", "7"]),
    "absolute-posix-path": "workspace=" + SLASH + "home" + SLASH + "someuser" + SLASH + "proj",
    "home-relative-path": "log at ~" + SLASH + ".config" + SLASH + "tool",
    "windows-path": "dir C:" + "\\" + "Users" + "\\" + "someuser",
    "file-url": "see file" + ":" + "//" + "host" + SLASH + "x",
    "private-key-block": "-----BEGIN " + "RSA PRIVATE" + " KEY-----",
    "secret-key-prefix": "key s" + "k-" + "a1B2" * 6,
    "github-token": "gh" + "p_" + "a1B2c3" * 6,
    "github-pat": "github" + "_pat_" + "a1B2c3" * 5,
    "aws-access-key": "AK" + "IA" + "ABCDEFGH12345678",
    "google-api-key": "AI" + "za" + "a1B2c3D" * 5,
    "google-oauth-token": "ya" + "29." + "a1B2c3" * 5,
    "slack-token": "xo" + "xb-" + "123456789012-abcdef",
    "jwt": "ey" + "J" + "a1B2c3d4e5f6" + ".ey" + "J" + "a1B2c3d4e5f6" + ".sig",
    "bearer-token": "Authorization: Bear" + "er " + "a1B2c3d4" * 3,
    "credential-assignment": '"api_' + 'key": "' + "zq9Xw7Lm2Pd4" + '"',
    "session-prefix-id": "se" + "s_" + "10eeA2c5effeN3Bf",
    "uuid": "-".join(["1b4e28ba", "2fa1", "41d2", "883f", "0016d3cca427"]),
    "session-id-field": '"session' + 'Id": "' + "abc123def456" + '"',
}

CLEAN_RECORD = {
    "series": "retrospective-01",
    "task": {"id": "T-03", "description": "Fix option parsing in a small CLI."},
    "configuration": {"model_id": "example-model-1.5-high", "scaffold_version": "1.17.6"},
    "attempt": 1,
    "checks": [{"name": "unit-tests", "outcome": "pass"}],
    "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "metrics": {"wall_seconds": 94.645, "input_tokens": 6828, "tokens": 19588712},
    "cost": {"basis": "list-price", "usd": 0.065351},
    "provenance": {
        "artifact": "rounds/retrospective-01/attempts/t-03.json",
        "source": "https://example.org/home/pricing",
        "contact": "maintainers" + AT + "example.org",
    },
    "note": "escaped decorator line \n" + AT + "app.get('/x') stays allowed",
}


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cpd.main(argv)
    return code, out.getvalue() + err.getvalue()


class RuleTests(unittest.TestCase):
    def test_every_rule_has_a_sample(self):
        self.assertEqual({rule.rule_id for rule in cpd.RULES}, set(SAMPLES))

    def test_each_sample_triggers_its_rule(self):
        for rule_id, line in SAMPLES.items():
            with self.subTest(rule=rule_id):
                fired = {rule.rule_id for _, rule in cpd.scan_text(line)}
                self.assertIn(rule_id, fired)

    def test_clean_record_passes(self):
        self.assertEqual(cpd.scan_text(json.dumps(CLEAN_RECORD, indent=2)), [])
        self.assertEqual(cpd.scan_text(json.dumps(CLEAN_RECORD)), [])

    def test_allowed_look_alikes(self):
        allowed = [
            "bench" + AT + "example.invalid",
            "ada" + AT + "example.test",
            "listening on 127.0.0.1",
            "version 1.17.6 and 20.0.14",
            "https://example.org/home/pricing/tmp/",
            "docs/tmp/notes.md and runs/x/var/y",
            '"tokens": 19588712, "output_tokens": 1278',
            "sha256 " + "ab" * 32,
        ]
        for line in allowed:
            with self.subTest(line=line):
                self.assertEqual(cpd.scan_text(line), [])

    def test_line_numbers(self):
        text = "ok\nok\n" + SAMPLES["email-address"] + "\n"
        self.assertEqual([number for number, _ in cpd.scan_text(text)], [3])


class FileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.rounds = self.root / "docs" / "rounds" / "r1"
        self.rounds.mkdir(parents=True)

    def write(self, path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_clean_tree_exits_zero(self):
        self.write(self.rounds / "attempt.json", json.dumps(CLEAN_RECORD))
        self.write(self.rounds / "article.md", "# Round 1\n\nFive of six passed.\n")
        code, output = run_main(["--root", str(self.root)])
        self.assertEqual(code, 0, output)
        self.assertIn("2 files scanned", output)

    def test_pack_source_and_viewer_are_scanned(self):
        for name in ("tasks/BB-015-incident-time/fixture/report.sql",
                     "tasks/pack-01.md", "docs/pack/data.js"):
            self.write(self.root / name, SAMPLES["email-address"])
        code, output = run_main(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertEqual(output.count("email-address"), 3)
        self.assertNotIn(SAMPLES["email-address"], output)

    def test_pilot_evidence_and_second_pack(self):
        for name in ("tasks/BB-018-upstream-py/fixture/solve.py", "docs/pilot/results.json",
                     "tasks/pack-02.md", "series/flight-01/withdrawn.json",
                     "series/flight-01/booking-review.json", "series/flight-01/evidence/demo/r1/attempt.json"):
            self.write(self.root / name, SAMPLES["email-address"])
        tests = self.root / cpd.EVIDENCE / "demo/r1/BB-016/tests.py"
        self.write(tests, 'token = object()\ntoken = pick(which, bids)\ntoken = "sensitive_value"\n')
        self.write(tests.parent / "unwanted.bin", "unscannable")
        _, findings = cpd.check(self.root)
        self.assertEqual(sum(f.rule_id == "email-address" for f in findings), 6)
        self.assertEqual([f.line for f in findings if f.rule_id == "credential-assignment"], [1, 2, 3])
        self.assertIn("unscannable-file-type", [f.rule_id for f in findings])

    def test_missing_rounds_directory_is_ok(self):
        code, _ = run_main(["--root", str(self.root / "nowhere")])
        self.assertEqual(code, 0)

    def test_findings_exit_one_and_never_echo_the_match(self):
        body = "\n".join(SAMPLES.values()) + "\n"
        self.write(self.rounds / "attempt.json", body)
        for extra in ([], ["--summary-only"]):
            with self.subTest(extra=extra):
                code, output = run_main(["--root", str(self.root)] + extra)
                self.assertEqual(code, 1)
                self.assertIn("docs/rounds/r1/attempt.json", output)
                for rule_id, line in SAMPLES.items():
                    self.assertIn(rule_id, output)
                    self.assertNotIn(line, output)
                    # No distinctive fragment of the value either.
                    for token in line.replace('"', " ").split():
                        if len(token) >= 12:
                            self.assertNotIn(token, output)
                self.assertNotIn(str(self.root), output)

    def test_legacy_logs_are_default_targets(self):
        log = self.root / "runs" / "some-run" / "agents" / "agy" / "agy-cli.log"
        self.write(log, "I0622 oauth: authenticated as " + SAMPLES["email-address"] + "\n")
        other = self.root / "runs" / "some-run" / "agents" / "pi" / "agent.log"
        self.write(other, SAMPLES["email-address"] + "\n")
        scanned, findings = cpd.check(self.root)
        self.assertEqual(scanned, 1)
        self.assertEqual(
            [(f.path, f.line, f.rule_id) for f in findings],
            [("runs/some-run/agents/agy/agy-cli.log", 1, "email-address")],
        )

    def test_explicit_paths_replace_defaults(self):
        self.write(self.rounds / "bad.json", SAMPLES["uuid"])
        good = self.write(self.root / "other" / "good.txt", "nothing here\n")
        code, _ = run_main(["--root", str(self.root), str(good)])
        self.assertEqual(code, 0)
        code, _ = run_main(["--root", str(self.root), str(self.root / "docs")])
        self.assertEqual(code, 1)

    def test_missing_explicit_path_is_usage_error(self):
        code, output = run_main(["--root", str(self.root), str(self.root / "absent.json")])
        self.assertEqual(code, 2)
        self.assertNotIn(str(self.root), output)

    def test_unscannable_and_binary_files_are_rejected_in_rounds(self):
        (self.rounds / "chart.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
        (self.rounds / "bad.json").write_bytes(b"\xff\xfe\x00\x01")
        (self.rounds / "nul.txt").write_bytes(b"abc\x00def")
        _, findings = cpd.check(self.root)
        self.assertEqual(
            sorted((Path(f.path).name, f.rule_id) for f in findings),
            [
                ("bad.json", "not-utf8-text"),
                ("chart.png", "unscannable-file-type"),
                ("nul.txt", "binary-content"),
            ],
        )

    def test_sensitive_file_name_is_reported(self):
        name = "someone" + AT + "mailhost" + ".com.json"
        self.write(self.rounds / name, "{}")
        _, findings = cpd.check(self.root)
        self.assertEqual([f.rule_id for f in findings], ["email-address-in-name"])

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unsupported")
    def test_symlinks_are_rejected_not_followed(self):
        secret = self.write(self.root / "outside.txt", SAMPLES["github-token"])
        try:
            os.symlink(secret, self.rounds / "link.json")
        except OSError:
            self.skipTest("cannot create symlinks here")
        _, findings = cpd.check(self.root)
        self.assertEqual([f.rule_id for f in findings], ["symlink"])


class RepositoryTests(unittest.TestCase):
    """docs/rounds/ in this checkout must be clean (vacuously, if absent).

    The legacy scaffold logs are deliberately not asserted here: they are
    checked by running the script, and fail until they are redacted.
    """

    def test_rounds_directory_is_clean(self):
        rounds = REPO_ROOT / cpd.ROUNDS_DIR
        if not rounds.is_dir():
            self.skipTest("docs/rounds/ does not exist yet")
        _, findings = cpd.check(REPO_ROOT, [rounds])
        self.assertEqual([f.render() for f in findings], [])


if __name__ == "__main__":
    unittest.main()
