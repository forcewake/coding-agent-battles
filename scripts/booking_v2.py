"""BB-016.1, a revision of the booking test exercise for future fresh runs.

It is derived in memory from the frozen BB-016 files. The calendars, checks and
scoring stay the same. The brief states every static rule, object() is allowed,
and class patterns and private from-imports are refused. Its receipts are not
BB-016 receipts and their scores must not be mixed. See tasks/booking-v2.md.

smoke, grade and replay execute submitted code, always in the offline sandbox.
"""
import argparse
import ast
from contextlib import contextmanager
import dataclasses
import json
import os
from pathlib import Path
import sys

if __package__:
    from . import booking_review as review
else:
    import booking_review as review

battle, isolate, replay = review.battle, review.isolate, review.replay
TASK = review.TASK
REVISION = "BB-016.1"
# Covers the frozen task, the runner and every generated file. Any drift stops all commands.
REVISION_SHA256 = "d7775a0ef224456e638190d98bc9377abdd49ccb4a7142a66a47e14ebbcdd34f"

JUDGE_CHANGES = ((
    "    except OSError:",
    '    except (UnicodeError, RecursionError, MemoryError):\n'
    '        return {"status": "invalid-tests", "detail": ["does not parse"]}\n'
    '    except OSError:',
), (
    "    except (SyntaxError, ValueError) as error:",
    "    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:",
), (
    'BANNED_ATTRS = {"format", "format_map"}',
    'BANNED_ATTRS = {"format", "format_map", "sys", "gi_frame", "ag_frame", "cr_frame", '
    '"tb_frame", "f_globals", "f_locals", "f_back", "f_builtins"}',
), (
    '''        if isinstance(node, ast.ClassDef):
            found.append("line %d: class definition" % line)
''',
    '''        if isinstance(node, ast.ClassDef):
            found.append("line %d: class definition" % line)
        if isinstance(node, ast.MatchClass):
            found.append("line %d: class pattern in match" % line)
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name.startswith("_"):
                    found.append("line %d: private import %s" % (line, alias.name))
                elif alias.name in BANNED_ATTRS or alias.name == "*":
                    found.append("line %d: restricted import %s" % (line, alias.name))
'''),)
RULES_START = "# ---------------------------------------------------------------- black-box rules\n"
RULES_END = "# ---------------------------------------------------------------- child: one variant\n"

RULES = """\
* Test behaviour only. Do not inspect the implementation.
* The whole file is checked before it runs. One broken static rule refuses the
  file and no check is credited, even if the offending line would never run.
  1. The file must be UTF-8 text that parses as Python.
  2. Import only from {imports}. Relative imports are refused.
  3. In a from-import, do not use `*` or import a name that starts with `_`
     or is listed under rule 6.
  4. Do not define a class.
  5. Do not use a class pattern such as `case int():` or `case object(x=y):` in
     a `match` statement. Other patterns are allowed.
  6. Do not use an attribute that starts with `_` or is called {attrs}.
     F-strings are allowed.
  7. Do not use a name that starts with `__`.
  8. Do not use any of the names {banned}.
* Only these builtins exist. {builtins}.
  Any other builtin raises `NameError`, which counts as a crash.
* `print` does nothing. `object()` is allowed, for example as an unknown id.
"""

BRIEF_CHANGES = (
    ("# BB-016 ·", "# BB-016.1 ·"),
    ("from the fixture directory.", "from this directory."),
    ("Tests must be deterministic and finish within a few seconds.",
     "Tests must be deterministic. The judge allows 5 seconds per build and 30 seconds\n"
     "  per batch, including process startup. A direct run of `smoke.py` has no time limit."),
    ("""* Test behaviour only. Do not inspect the implementation. The judge refuses a
  file that imports anything except `collections`, `functools`, `itertools`
  and `math`, defines a class, touches an attribute starting with `_`, calls
  `.format`, or uses `getattr`, `type`, `dir`, `vars`, `id`, `open`, `eval`,
  `exec` and similar names. `print` does nothing.
""", None),  # Replaced by RULES.
    ("Passing the smoke run means only that your tests pass on one correct build.",
     "The smoke run checks every static rule first, then runs your tests with the same\n"
     "builtins as the judge. Passing it means only that the file follows the rules and\n"
     "that your tests pass on one correct build."),
)

SMOKE = '''"""Check the static rules, then run tests.py on the bundled correct calendar.

A pass does not show that the tests catch any bug or accept the other correct builds.
"""
import ast
from pathlib import Path
import sys
import traceback

RULES = %s


%sdef report():
    """Return (static violations, {test name: problem or None}). Nothing runs after a violation."""
    try:
        with open(Path(__file__).with_name("tests.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), "tests.py")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        return ["does not parse: %%s" %% error], {}
    broken = violations(tree)
    if broken:
        return broken, {}
    import booking

    def attempt(call, *args):
        try:
            call(*args)
        except BaseException as error:
            lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "tests.py"]
            return "line %%s: %%s" %% (lines[-1] if lines else "?", type(error).__name__)

    namespace = {"__builtins__": safe_builtins(), "__name__": "tests"}
    problem = attempt(exec, compile(tree, "tests.py", "exec"), namespace)
    if problem:
        return [], {"module": problem}
    return [], {name: attempt(test, lambda: booking.Calendar()) for name, test in list(namespace.items())
                if name.startswith("test_") and callable(test)}


def render(broken, results):
    """Print the feedback and return the exit status."""
    for line in broken:
        print("REFUSED ", line)
    for name, problem in results.items():
        print("FAIL " if problem else "ok   ", name, problem or "")
    if broken:
        print("smoke: static rules broken, no test was run")
    elif not results:
        print("smoke: no test_* function in tests.py")
    elif any(results.values()):
        print("smoke: not every test passes on the correct calendar")
    else:
        print("smoke: static rules hold, %%d tests pass on the correct calendar" %% len(results))
        return 0
    print("\\nRules for tests.py\\n" + RULES)
    return 1


if __name__ == "__main__":
    sys.exit(render(*report()))
'''

# Lets the command line obtain the smoke report as data from inside the sandbox.
REPORT = b"""import json, os, sys
sys.path.insert(0, os.getcwd())
import smoke
json.dump(smoke.report(), sys.stdout)
"""


def replace(text, changes):
    for old, new in changes:
        battle.require(text.count(old) == 1, "replacement must match exactly once")
        text = text.replace(old, new)
    return text


def build(judge, brief):
    """Generate the files of this revision. The rules have one source, the judge itself."""
    judge = replace(judge.decode(), JUDGE_CHANGES)
    battle.require(judge.count(RULES_START) == judge.count(RULES_END) == 1, "rules section not found")
    source = judge.split(RULES_START)[1].split(RULES_END)[0].lstrip()
    found = {"ast": ast}
    exec(source, found)  # Trusted text from the digest-checked judge, never a submission.

    def ticks(names, last=", "):
        names = [f"`{n}`" for n in sorted(names)]
        return ", ".join(names[:-1]) + last + names[-1]

    rules = RULES.format(imports=ticks(found["ALLOWED_IMPORTS"], " and "),
                         attrs=ticks(found["BANNED_ATTRS"], " or "),
                         banned=ticks(found["BANNED_NAMES"]),
                         builtins=ticks([*found["SAFE_NAMES"], "print"]))
    changes = [(old, rules if new is None else new) for old, new in BRIEF_CHANGES]
    files = {"judge.py": judge, "task.md": replace(brief.decode(), changes),
             "fixture/smoke.py": SMOKE % (repr(rules), source)}
    return {**{k: v.encode() for k, v in files.items()}, "report.py": REPORT}


@contextmanager
def staged():
    """Yield this revision as a task in a temporary folder, after checking its pinned identity."""
    with review.judges() as (_, task):  # Verifies the frozen pack and the first judge revision.
        files = build(battle.file_bytes(task.path / "judge.py"), battle.file_bytes(task.path / "task.md"))
        parts = {name: battle.sha(body) for name, body in files.items()}
        parts["base"] = battle.sha(battle.encode(battle.identity(TASK)))
        battle.require(battle.sha(battle.encode(parts)) == REVISION_SHA256, "revision drift")
        for name, body in files.items():
            (task.path / name).write_bytes(body)
        yield task


def outside(path):
    """Refuse the repository itself, also through links or another letter case."""
    real = path.resolve()
    battle.require(not any(p.exists() and p.samefile(battle.ROOT) for p in (real, *real.parents)),
                   "choose a workspace outside the repository")


def submission(task, path):
    """Read the workspace through one directory handle. Links and special files are refused."""
    outside(path)
    expected = battle.starter(task)
    folder = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        found = set(os.listdir(folder)) - {".git", "__pycache__"}
        battle.require(found == set(expected), "missing or unexpected workspace files")
        files = {name: replay.read_file(folder, name) for name in expected}
    finally:
        os.close(folder)
    for name, body in expected.items():
        battle.require(name == task.editable or files[name] == body, f"changed protected file {name}")
    code = files[task.editable]
    battle.require(code and code.strip(), "empty submission")
    return code


def known(code):
    """The fields that a receipt must share with a replay before anything is executed."""
    folder = Path(__file__).resolve().parent
    runner = {n: battle.sha(battle.file_bytes(folder / n)) for n in (
        "booking_v2.py", "booking_review.py", "replay_flight.py", "isolate.py")}
    return {"task": REVISION, "revision_sha256": REVISION_SHA256,
            "runtime": {"python": ".".join(map(str, sys.version_info[:2])), "platform": sys.platform},
            "runner_sha256": battle.sha(battle.encode(runner)), "solution_sha256": battle.sha(code)}


def grade(task, code):
    checks = battle.cases(TASK)
    statuses = review.measure(task, code, checks)
    return {**known(code), **review.score(statuses, checks), "statuses": statuses}


def read_receipt(path):
    folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        raw = replay.read_file(folder, path.name)
    finally:
        os.close(folder)
    battle.require(raw is not None, "missing receipt")
    return battle.decode(raw)


def smoke(task, code):
    broken, results = battle.run(dataclasses.replace(task, entry="report.py"), code, b"")
    names = {}
    exec(compile(battle.file_bytes(task.path / "fixture/smoke.py"), "smoke.py", "exec"), names)
    return names["render"](broken, results)


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    for action, text in (("prepare", "create a new agent workspace"),
                         ("smoke", "check the static rules, then one correct calendar"),
                         ("grade", "print a receipt, exit 1 if any check failed"),
                         ("replay", "grade again and compare with a receipt")):
        sub = commands.add_parser(action, help=text)
        sub.add_argument("workspace", type=Path)
        if action == "replay":
            sub.add_argument("receipt", type=Path)
    args = parser.parse_args(args)
    previous, battle.ISOLATED = battle.ISOLATED, True
    try:
        battle.require(os.name == "posix", "a supported POSIX sandbox is required")
        with staged() as task:
            if args.action == "prepare":
                outside(args.workspace)
                battle.prepare(task, args.workspace)
                print(f"{REVISION} is ready. Give the agent only the new directory and task.md.")
                return 0
            code = submission(task, args.workspace)
            if args.action == "smoke":
                return smoke(task, code)
            if args.action == "grade":
                result = grade(task, code)
                print(json.dumps(result, indent=2))
                return int(bool(result["failed"]))
            recorded = read_receipt(args.receipt)
            battle.require(isinstance(recorded, dict)
                           and all(recorded.get(k) == v for k, v in known(code).items()),
                           "receipt identity mismatch")
            result = grade(task, code)
            battle.require(battle.encode(result) == battle.encode(recorded), "receipt does not match replay")
            print(f"Receipt reproduced. Original verdict {result['verdict']}, "
                  f"{result['passed']}/{result['total']}.")
            return 0
    except isolate.Unavailable as exc:
        print(f"Offline isolation unavailable, nothing was graded. {exc}", file=sys.stderr)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Cannot {args.action}: {exc}", file=sys.stderr)
    finally:
        battle.ISOLATED = previous
    return 2


if __name__ == "__main__":
    sys.exit(main())
