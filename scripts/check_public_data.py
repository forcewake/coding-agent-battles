#!/usr/bin/env python3
"""Public-data safety check.

Scans files that are, or are about to be, public and fails if they contain
data that must not be published: personal addresses, local filesystem paths,
credentials, or provider session identifiers.

Default targets, relative to the repository root:

- every file under ``docs/rounds/``, ``docs/pack/`` ``docs/pilot/`` and ``docs/hard/``
- Flight 01 and Flight 02 solutions, receipts and attempt records
- Pack 01, 02 and 03 briefs, fixtures, verifiers and controls under ``tasks/``
- the legacy scaffold logs ``runs/*/agents/agy/agy-cli.log``

Paths given on the command line replace the default targets.

The check never prints the text it matched. A finding is reported as
``path:line: rule``; look at the line locally to see the value.

Exit status: 0 clean, 1 findings, 2 usage or I/O error.

Standard library only. No network access. Read-only.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

ROUNDS_DIR = "docs/rounds"
EXPORTS = (ROUNDS_DIR, "docs/pack", "docs/pilot", "docs/hard")
EVIDENCE = "series/flight-01/evidence"
HARD_EVIDENCE = "series/flight-02/evidence"
LEGACY_LOG_GLOB = "runs/*/agents/agy/agy-cli.log"

# Text formats that can be scanned line by line. Anything else under
# docs/rounds/ is rejected, because an unscannable file cannot be shown safe.
ROUNDS_TEXT_SUFFIXES = frozenset(
    {".json", ".jsonl", ".csv", ".tsv", ".md", ".txt", ".html", ".css", ".js", ".svg"}
)

# Domains reserved for documentation and testing (RFC 2606, RFC 6761).
RESERVED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")
RESERVED_EMAIL_TLDS = (".invalid", ".test", ".example", ".localhost")

NON_ROUTABLE_IPS = frozenset({"127.0.0.1", "0.0.0.0", "255.255.255.255"})


@dataclass(frozen=True)
class Rule:
    rule_id: str
    category: str
    pattern: "re.Pattern[str]"
    # Returns True when a match is acceptable and must not be reported.
    allow: Optional[Callable[["re.Match[str]"], bool]] = None


@dataclass(frozen=True)
class Finding:
    path: str
    line: int  # 0 means the file itself (name, type, encoding)
    rule_id: str
    category: str

    def render(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: {self.rule_id} [{self.category}]"


def _email_allowed(match: "re.Match[str]") -> bool:
    domain = match.group("domain").lower()
    if domain in RESERVED_EMAIL_DOMAINS:
        return True
    if any(domain.endswith("." + reserved) for reserved in RESERVED_EMAIL_DOMAINS):
        return True
    return any(domain.endswith(tld) for tld in RESERVED_EMAIL_TLDS)


def _ip_allowed(match: "re.Match[str]") -> bool:
    text = match.group(0)
    if text in NON_ROUTABLE_IPS:
        return True
    # Not an address if any part is out of range (for example a version string).
    return any(int(part) > 255 for part in text.split("."))


def _rx(pattern: str, flags: int = 0) -> "re.Pattern[str]":
    return re.compile(pattern, flags)


RULES: tuple[Rule, ...] = (
    # --- personal addresses -------------------------------------------------
    Rule(
        "email-address",
        "personal-address",
        # The lookbehind rejects a start right after a backslash, so an escaped
        # newline followed by a decorator ("\n@app.get") is not read as an address.
        _rx(
            r"(?<![A-Za-z0-9._%+\-\\])[A-Za-z0-9._%+\-]+@"
            r"(?P<domain>[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,})"
        ),
        _email_allowed,
    ),
    Rule(
        "ip-address",
        "personal-address",
        _rx(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])"),
        _ip_allowed,
    ),
    # --- local filesystem paths ---------------------------------------------
    Rule(
        "absolute-posix-path",
        "path",
        # Preceding character must not continue a URL or a relative path, so
        # "https://host/home/x" and "docs/tmp/x" are not reported.
        _rx(
            r"(?<![\w./\-])/(?:home|Users|root|tmp|var|etc|opt|mnt|private|Volumes|usr|srv)"
            r"(?=/|\b)"
        ),
    ),
    Rule("home-relative-path", "path", _rx(r"(?<![\w/])~/")),
    Rule("windows-path", "path", _rx(r"(?<![A-Za-z])[A-Za-z]:\\+[\w.]")),
    Rule("file-url", "path", _rx(r"file://", re.IGNORECASE)),
    # --- credentials --------------------------------------------------------
    Rule("private-key-block", "credential", _rx(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    Rule("secret-key-prefix", "credential", _rx(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}")),
    Rule("github-token", "credential", _rx(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}")),
    Rule("github-pat", "credential", _rx(r"github_pat_[A-Za-z0-9_]{20,}")),
    Rule("aws-access-key", "credential", _rx(r"(?<![A-Z0-9])A[KS]IA[0-9A-Z]{16}(?![A-Z0-9])")),
    Rule("google-api-key", "credential", _rx(r"AIza[0-9A-Za-z_\-]{35}")),
    Rule("google-oauth-token", "credential", _rx(r"ya29\.[A-Za-z0-9_\-]{20,}")),
    Rule("slack-token", "credential", _rx(r"xox[abprs]-[A-Za-z0-9\-]{10,}")),
    Rule("jwt", "credential", _rx(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.")),
    Rule("bearer-token", "credential", _rx(r"Bearer\s+[A-Za-z0-9._~+/\-]{16,}", re.IGNORECASE)),
    Rule(
        "credential-assignment",
        "credential",
        # A credential-like key followed by a value that contains a letter.
        # Plural metric names such as "tokens" do not match.
        _rx(
            r"(?<![A-Za-z])(?:api[_\-]?key|secret|token|password|passwd|authorization|"
            r"access[_\-]?key|client[_\-]?secret|credentials?)"
            r"[\"']?\s*[:=]\s*[\"']?(?=[^\s\"',]*[A-Za-z])[^\s\"',]{8,}",
            re.IGNORECASE,
        ),
    ),
    # --- provider session identifiers ---------------------------------------
    Rule("session-prefix-id", "session-identifier", _rx(r"(?<![A-Za-z0-9])ses_[A-Za-z0-9]{10,}")),
    Rule(
        "uuid",
        "session-identifier",
        _rx(
            r"(?<![0-9A-Fa-f\-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
            r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f\-])"
        ),
    ),
    Rule(
        "session-id-field",
        "session-identifier",
        _rx(
            r"(?:(?:session|conversation|thread|trajectory|request|trace|rollout)[_\-]?id"
            r"|telemetry[_\-]?session)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{6,}",
            re.IGNORECASE,
        ),
    ),
)


def scan_text(text: str) -> list[tuple[int, Rule]]:
    """Return (line number, rule) for every rule that fires, once per line."""
    hits: list[tuple[int, Rule]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for rule in RULES:
            for match in rule.pattern.finditer(line):
                if rule.allow is not None and rule.allow(match):
                    continue
                hits.append((number, rule))
                break
    return hits


def _display(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        # Outside the root: show the name only, never an absolute local path.
        return path.name


def _is_under(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


# "token" in these BB-016 suites names a booking ID or a deliberately
# missing ID. Bind manual review to exact bytes, specific lines and one
# heuristic. An edit, a different exercise or another rule still fails.
REVIEWED_BOOKING_IDS = {
    "bbd3f8c128a2e5cdd72559a7a9b4f8b3f435a219a52de14782ddcf7dc6c9670a": {31},
    "7c6f905b9a4a196d33f9fc2d9d298d214846cbb01b715ff868c3d0ea7d2d56df": {64, 72},
    "f14e4303419ff774161c4a92a26f9d20facdbf48c6317edd2a798f713793d71e": {117},
    "e5824e1c71605c3ee6c96927666047776d702b16128a453532e1f0f4e3d3fe48": {87, 159, 177, 251},
    "b71ca04ad5d7e614ad29e9097078437dfa869f8728e3f53f6eb71a026fd6fc07": {40, 99, 108, 110, 126, 128, 213, 231},
}


def scan_file(path: Path, root: Path) -> list[Finding]:
    shown = _display(path, root)
    findings: list[Finding] = []
    in_rounds = any(_is_under(path.parent, root / folder) for folder in EXPORTS)

    def add(line: int, rule_id: str, category: str) -> None:
        findings.append(Finding(shown, line, rule_id, category))

    if path.is_symlink():
        add(0, "symlink", "file-policy")
        return findings

    # The file name is public too.
    for _, rule in scan_text(shown):
        add(0, rule.rule_id + "-in-name", rule.category)

    if any(_is_under(path.parent, root / d) for d in (EVIDENCE, HARD_EVIDENCE)) and path.suffix not in {".json", ".sql", ".py", ".mjs"}:
        add(0, "unscannable-file-type", "file-policy")
        return findings

    if in_rounds and path.suffix.lower() not in ROUNDS_TEXT_SUFFIXES:
        add(0, "unscannable-file-type", "file-policy")
        return findings

    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        add(0, "not-utf8-text", "file-policy")
        return findings

    if "\x00" in text:
        add(0, "binary-content", "file-policy")
        return findings

    reviewed = ()
    if _is_under(path.parent, root / EVIDENCE) and path.parts[-2:] == ("BB-016", "tests.py"):
        reviewed = REVIEWED_BOOKING_IDS.get(hashlib.sha256(text.encode()).hexdigest(), ())
    for line, rule in scan_text(text):
        if line in reviewed and rule.rule_id == "credential-assignment":
            continue
        add(line, rule.rule_id, rule.category)
    return findings


def _walk(path: Path) -> Iterable[Path]:
    if path.is_symlink() or path.is_file():
        yield path
        return
    for child in sorted(path.rglob("*")):
        if child.is_symlink() or child.is_file():
            yield child


def default_targets(root: Path) -> list[Path]:
    targets: list[Path] = []
    for folder in (*EXPORTS, EVIDENCE, HARD_EVIDENCE):
        if (root / folder).is_dir() or (root / folder).is_symlink():
            targets.extend(_walk(root / folder))
    targets.extend(sorted((root / EVIDENCE).parent.glob("*.json")))
    targets.extend(sorted((root / HARD_EVIDENCE).parent.glob("*.json")))
    for item in sorted((root / "tasks").glob("BB-0*")):
        if not re.fullmatch(r"BB-0(?:1[3-9]|2[0-4])-.+", item.name):
            continue
        targets.extend(f for f in _walk(item) if "__pycache__" not in f.parts)
    targets.extend(sorted((root / "tasks").glob("pack-0[123].md")))
    targets.extend(sorted((root / "tasks").glob("booking-*.md")))
    targets.extend(sorted(root.glob(LEGACY_LOG_GLOB)))
    return targets


def check(root: Path, paths: Sequence[Path] = ()) -> tuple[int, list[Finding]]:
    """Scan and return (number of files scanned, findings)."""
    if paths:
        files: list[Path] = []
        for path in paths:
            if not path.exists() and not path.is_symlink():
                raise FileNotFoundError(_display(path, root))
            files.extend(_walk(path))
    else:
        files = default_targets(root)
    findings: list[Finding] = []
    for file in files:
        findings.extend(scan_file(file, root))
    return len(files), findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail if public data files contain personal addresses, local paths, "
        "credentials or provider session identifiers. Matched text is never printed."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help=f"files or directories to scan (default: {ROUNDS_DIR}/, docs/pack/, Pack 01 tasks and {LEGACY_LOG_GLOB})",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: parent of scripts/)",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="print counts per file and rule instead of one line per finding",
    )
    args = parser.parse_args(argv)

    try:
        scanned, findings = check(args.root, args.paths)
    except FileNotFoundError as exc:
        print(f"error: no such path: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        # Report the error class only; OS messages can embed absolute paths.
        print(f"error: could not read a target ({type(exc).__name__})", file=sys.stderr)
        return 2

    if not findings:
        print(f"public-data check: OK ({scanned} files scanned)")
        return 0

    if args.summary_only:
        counts: dict[tuple[str, str], int] = {}
        for finding in findings:
            key = (finding.path, finding.rule_id)
            counts[key] = counts.get(key, 0) + 1
        for (path, rule_id), count in sorted(counts.items()):
            print(f"{path}: {rule_id} x{count}")
    else:
        for finding in findings:
            print(finding.render())

    files_hit = len({finding.path for finding in findings})
    print(
        f"public-data check: FAILED ({len(findings)} findings in {files_hit} of "
        f"{scanned} files; matched text is not shown)",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
