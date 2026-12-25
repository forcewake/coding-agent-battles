"""Public intake checks use authored controls as data, never execution."""
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import community as c


def sample(packs=("pack-01",)):
    data = c.draft("trial", "node-agent", packs, 3)
    data.update(plan_commit="1" * 40, settings=dict.fromkeys(c.CONFIG, "example"),
                concurrency=1, timebox_seconds=300, invalid_reasons=["provider-outage"])
    _, catalog = c.manifests(packs)
    for row in data["attempts"]:
        key = row["task"]
        pack, task = catalog[key]
        fail = row["attempt"] == 2
        variant = "near-miss" if fail else "reference"
        receipt = dict(task["controls"][variant])
        del receipt["smoke"]
        receipt.update(pack=pack, task=key, task_sha256=task["task_sha256"],
                       solution_sha256=task["sha256"][variant + "/" + task["edit"]])
        row.update(outcome=receipt["verdict"], reason="wrong-change" if fail else None,
                   start="2026-01-02T03:04:05Z", end="2026-01-02T03:04:11.123Z",
                   agent_exit=0, verifier_exit=int(fail), agent_log_sha256="b" * 64,
                   verifier_log_sha256="c" * 64, receipt=receipt)
    return data


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
        status = c.main(list(args))
    return status, out.getvalue()


class CommunityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "trial--node-agent.json"

    def test_scaffold_no_overwrite_and_roundtrip(self):
        args = ("init", str(self.file), "--series", "trial", "--config", "node-agent")
        self.assertEqual(cli(*args)[0], 0)
        data = c.read(self.file)
        self.assertEqual(len(data["attempts"]), 12)
        self.assertEqual(cli("validate", str(self.file))[0], 2)
        self.file.write_text(json.dumps(sample()))
        self.assertEqual(cli(*args)[0], 2)
        self.assertEqual(cli("validate", str(self.file))[0], 0)

    def test_both_packs_and_all_repetitions(self):
        data = sample(c.PACKS)
        self.assertEqual(len(data["attempts"]), 18)
        c.validate(data)
        data["attempts"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            c.validate(data)

    def test_fail_missing_invalid_replacement_and_repair_stay_separate(self):
        data = sample()
        rows = data["attempts"]
        rows[0] = dict(c.blank("BB-013", 1), outcome="missing", reason="No machine available")
        replacement = dict(rows[1], kind="replacement", parent=1, attempt=4)
        rows[1].update(outcome="invalid", reason="provider-outage", verifier_exit=None,
                       receipt=None, verifier_log_sha256=None)
        rows[2].update(outcome="fail", reason="timeout", verifier_exit=None, receipt=None,
                       verifier_log_sha256=None, agent_exit=None)
        rows.extend([replacement, dict(rows[3], kind="repair", parent=2, attempt=4,
                                       change="Clarified the contract")])
        c.validate(data)
        rows.append(dict(replacement, attempt=5))
        with self.assertRaisesRegex(ValueError, "replacement"):
            c.validate(data)

    def test_shape_timing_identity_and_status(self):
        for changes in [dict(task="unknown"), dict(attempt=True), dict(attempt=2),
                        dict(kind="repair"), dict(change="unlabelled"), dict(agent_exit=False),
                        dict(end="2026-01-02T03:12:00Z"),
                        dict(end="2025-01-02T03:04:05Z"), dict(start="2026-01-02T03:04:05"),
                        dict(agent_log_sha256="invented"), dict(verifier_exit=1), dict(receipt=None),
                        dict(outcome="invalid", reason="provider-outage"), dict(outcome="missing"),
                        dict(reported_model="https" + "://example.invalid"), dict(extra="field")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                data = sample()
                data["attempts"][0].update(changes)
                c.validate(data)
        data = sample()
        data["pack_sha256"]["pack-01"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "manifest"):
            c.validate(data)

    def test_forged_receipt_cannot_drop_misses_or_change_pack(self):
        data = sample()
        for changes in [dict(pack="pack-02"), dict(task_sha256="a" * 64), dict(task="BB-014"),
                        dict(solution_sha256=None), dict(total=0), dict(failed=["unknown"]),
                        dict(critical_failed=[]), dict(passed=1), dict(verdict="pass")]:
            copy = deepcopy(data)
            copy["attempts"][4]["receipt"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                c.validate(copy)

    def test_telemetry_statuses_and_unknown_values(self):
        data = sample()
        metrics = data["attempts"][0]["telemetry"]
        metrics["output_tokens"].update(status="measured", value=12, source="client")
        metrics["estimated_usd"].update(status="estimated", value="0.012", source="plan table 1")
        metrics["billed_usd"].update(status="measured", value="0", source="invoice")
        c.validate(data)
        for key, changes in [("input_tokens", dict(value=0)), ("output_tokens", dict(source=None)),
                             ("output_tokens", dict(value=True)), ("billed_usd", dict(status="estimated")),
                             ("estimated_usd", dict(status="measured"))]:
            copy = deepcopy(data)
            copy["attempts"][0]["telemetry"][key].update(changes)
            with self.subTest(key=key, changes=changes), self.assertRaises(ValueError):
                c.validate(copy)

    def test_same_series_must_share_one_plan(self):
        data = sample()
        self.file.write_text(json.dumps(data))
        second = self.root / "other.json"
        second.write_text(json.dumps(data))
        paths = ("validate", str(self.file), str(second))
        self.assertIn("duplicate", cli(*paths)[1])
        second.write_text(json.dumps(dict(data, config="second")))
        self.assertEqual(cli(*paths)[0], 0)
        second.write_text(json.dumps(dict(data, config="second", concurrency=2)))
        self.assertIn("inconsistent", cli(*paths)[1])

    def test_no_private_echo_duplicates_or_symlinks(self):
        secret = "s" + "k-" + "x" * 32
        data = sample()
        data["settings"]["version"] = secret
        raw = json.dumps(data).replace(secret, r"\u0073" + secret[1:])
        self.file.write_text(raw)
        code, output = cli("validate", str(self.file))
        self.assertEqual(code, 2)
        self.assertNotIn(secret, output)
        self.assertIn("private", output)
        self.file.write_text('{"a":1,"a":2}')
        self.assertIn("duplicate", cli("validate", str(self.file))[1])
        self.file.write_text(json.dumps(sample()))
        with patch.object(c, "INBOX", self.root):
            self.assertEqual(cli("validate")[0], 0)
            (self.root / "second.json").symlink_to(self.file)
            self.assertEqual(cli("validate")[0], 2)
