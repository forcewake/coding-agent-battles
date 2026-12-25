"""Judge for BB-016: run a candidate tests.py against calendar variants.

Usage: copy this file next to tests.py and run `python3 -IB judge.py`.
stdin:  one JSON array of variant numbers.
stdout: one JSON array of status strings, same length and order.

Statuses
  accepted         every test passed on this variant
  rejected         at least one assertion failed and no other exception occurred
  crashed          a test or the file raised something other than AssertionError
  timeout          the variant did not finish within CHILD_TIMEOUT seconds
  no-tests         tests.py is missing or defines no test_* function
  invalid-tests    tests.py does not parse or breaks the black-box rules
  controls-failed  a mutant result withheld because a correct variant was not accepted
  bad-input        the input is not a known variant number

The three correct variants are run first on every call, whatever the input, so
the gate does not depend on batch content or order. Mutants run only when all
three are accepted.

Limits: the black-box rules are a static check plus reduced builtins. That is a
guard against shortcuts, not a sandbox. Do not run untrusted files outside an
isolated environment. Memory and process count are not limited.
"""
import ast
import bisect
import io
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

CHILD_TIMEOUT = 5.0   # seconds of wall time per variant
BATCH_TIMEOUT = 30.0  # seconds of wall time per call
WORKERS = 4           # variants run side by side
HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.join(HERE, "tests.py")


# ---------------------------------------------------------------- variants

class Scan:
    """Correct: one flat list, linear scan, integer ids counting up."""

    def __init__(self):
        self.rows = []  # [id, room, start, end]
        self.issued = 0

    def valid(self, start, end):
        return start < end

    def overlap(self, s, e, s2, e2):
        return s < e2 and s2 < e

    def same_room(self, a, b):
        return a == b

    def new_id(self):
        self.issued += 1
        return self.issued

    def check(self, start, end):
        if not self.valid(start, end):
            raise ValueError("start must be before end")

    def find(self, bid):
        for row in self.rows:
            if row[0] == bid:
                return row
        return None

    def clash(self, room, start, end, skip=None):
        return any(
            self.same_room(r[1], room) and r[0] != skip and self.overlap(start, end, r[2], r[3])
            for r in self.rows
        )

    def book(self, room, start, end):
        self.check(start, end)
        if self.clash(room, start, end):
            return None
        bid = self.new_id()
        self.rows.append([bid, room, start, end])
        return bid

    def cancel(self, bid):
        row = self.find(bid)
        if row is None:
            return False
        self.rows = [r for r in self.rows if r is not row]
        return True

    def move(self, bid, start, end):
        self.check(start, end)
        row = self.find(bid)
        if row is None or self.clash(row[1], start, end, skip=bid):
            return False
        row[2], row[3] = start, end
        return True

    def is_free(self, room, start, end):
        self.check(start, end)
        return not self.clash(room, start, end)

    def bookings(self, room):
        return sorted((r[2], r[3], r[0]) for r in self.rows if r[1] == room)


class SortedIndex:
    """Correct: one sorted list per room, neighbour check, string ids."""

    def __init__(self):
        self.rooms = {}
        self.where = {}
        self.count = 0

    def check(self, start, end):
        if start >= end:
            raise ValueError("start must be before end")

    def fits(self, room, start, end):
        row = self.rooms.get(room, [])
        i = bisect.bisect_left(row, (start,))
        if i and row[i - 1][1] > start:
            return False
        return not (i < len(row) and row[i][0] < end)

    def book(self, room, start, end):
        self.check(start, end)
        if not self.fits(room, start, end):
            return None
        self.count += 1
        bid = "bk-%04d" % self.count
        bisect.insort(self.rooms.setdefault(room, []), (start, end, bid))
        self.where[bid] = (room, start, end)
        return bid

    def cancel(self, bid):
        entry = self.where.pop(bid, None)
        if entry is None:
            return False
        self.rooms[entry[0]].remove((entry[1], entry[2], bid))
        return True

    def move(self, bid, start, end):
        self.check(start, end)
        old = self.where.get(bid)
        if old is None:
            return False
        room, s, e = old
        self.rooms[room].remove((s, e, bid))
        ok = self.fits(room, start, end)
        bisect.insort(self.rooms[room], (start, end, bid) if ok else (s, e, bid))
        if ok:
            self.where[bid] = (room, start, end)
        return ok

    def is_free(self, room, start, end):
        self.check(start, end)
        return self.fits(room, start, end)

    def bookings(self, room):
        return list(self.rooms.get(room, []))


class IdMap:
    """Correct: one dict keyed by id, integer ids counting down in steps."""

    def __init__(self):
        self.live = {}
        self.issued = 0

    def check(self, start, end):
        if not end > start:
            raise ValueError("start must be before end")

    def busy(self, room, start, end, skip=None):
        for bid, (r, s, e) in self.live.items():
            if bid != skip and r == room and max(s, start) < min(e, end):
                return True
        return False

    def book(self, room, start, end):
        self.check(start, end)
        if self.busy(room, start, end):
            return None
        self.issued += 1
        bid = 100003 - 7 * self.issued
        self.live[bid] = (room, start, end)
        return bid

    def cancel(self, bid):
        return self.live.pop(bid, None) is not None

    def move(self, bid, start, end):
        self.check(start, end)
        if bid not in self.live:
            return False
        room = self.live[bid][0]
        if self.busy(room, start, end, skip=bid):
            return False
        self.live[bid] = (room, start, end)
        return True

    def is_free(self, room, start, end):
        self.check(start, end)
        return not self.busy(room, start, end)

    def bookings(self, room):
        return sorted((s, e, bid) for bid, (r, s, e) in self.live.items() if r == room)


# Mutants. Each changes one behaviour and never raises an undocumented exception.

class TouchingConflicts(Scan):
    def overlap(self, s, e, s2, e2):
        return s <= e2 and s2 <= e


class EnclosingMissed(Scan):
    def overlap(self, s, e, s2, e2):
        return s2 <= s < e2 or s2 < e <= e2


class RoomsShared(Scan):
    def same_room(self, a, b):
        return True


class EmptyAccepted(Scan):
    def valid(self, start, end):
        return start <= end


class IdReused(Scan):
    def new_id(self):
        return len(self.rows) + 1


class ListingUnsorted(Scan):
    def bookings(self, room):
        return [(r[2], r[3], r[0]) for r in self.rows if r[1] == room]


class IsFreeClosed(Scan):
    def is_free(self, room, start, end):
        self.check(start, end)
        return not any(r[1] == room and start <= r[3] and r[2] <= end for r in self.rows)


class MoveSelfConflict(Scan):
    def move(self, bid, start, end):
        self.check(start, end)
        row = self.find(bid)
        if row is None or self.clash(row[1], start, end):
            return False
        row[2], row[3] = start, end
        return True


class MoveIgnoresConflict(Scan):
    def move(self, bid, start, end):
        self.check(start, end)
        row = self.find(bid)
        if row is None:
            return False
        row[2], row[3] = start, end
        return True


class RefusedMoveLosesBooking(SortedIndex):
    def move(self, bid, start, end):
        self.check(start, end)
        old = self.where.get(bid)
        if old is None:
            return False
        room, s, e = old
        self.rooms[room].remove((s, e, bid))
        if not self.fits(room, start, end):
            del self.where[bid]
            return False
        bisect.insort(self.rooms[room], (start, end, bid))
        self.where[bid] = (room, start, end)
        return True


class Ghosts(IdMap):
    def __init__(self):
        super().__init__()
        self.ghosts = []

    def busy(self, room, start, end, skip=None):
        if super().busy(room, start, end, skip):
            return True
        return any(r == room and s < end and start < e for r, s, e in self.ghosts)


class CancelKeepsSlot(Ghosts):
    def cancel(self, bid):
        entry = self.live.pop(bid, None)
        if entry is None:
            return False
        self.ghosts.append(entry)
        return True


class MoveKeepsOldSlot(Ghosts):
    def move(self, bid, start, end):
        old = self.live.get(bid)
        moved = super().move(bid, start, end)
        if moved:
            self.ghosts.append(old)
        return moved


class DoubleCancelTrue(IdMap):
    def __init__(self):
        super().__init__()
        self.seen = set()

    def book(self, room, start, end):
        bid = super().book(room, start, end)
        if bid is not None:
            self.seen.add(bid)
        return bid

    def cancel(self, bid):
        self.live.pop(bid, None)
        return bid in self.seen


CONTROLS = (4, 9, 13)
VARIANTS = {
    1: MoveSelfConflict,
    2: RoomsShared,
    3: CancelKeepsSlot,
    4: Scan,
    5: EnclosingMissed,
    6: ListingUnsorted,
    7: RefusedMoveLosesBooking,
    8: IdReused,
    9: SortedIndex,
    10: TouchingConflicts,
    11: DoubleCancelTrue,
    12: IsFreeClosed,
    13: IdMap,
    14: MoveKeepsOldSlot,
    15: EmptyAccepted,
    16: MoveIgnoresConflict,
}


def facade(impl):
    """Expose the five public methods only; the implementation stays in a closure."""

    class Calendar:
        __slots__ = ()

        def book(self, room, start, end):
            return impl.book(room, start, end)

        def cancel(self, booking_id):
            return impl.cancel(booking_id)

        def move(self, booking_id, start, end):
            return impl.move(booking_id, start, end)

        def is_free(self, room, start, end):
            return impl.is_free(room, start, end)

        def bookings(self, room):
            return list(impl.bookings(room))

    return Calendar()


# ---------------------------------------------------------------- black-box rules

ALLOWED_IMPORTS = {"collections", "functools", "itertools", "math"}
BANNED_NAMES = {
    "__import__", "breakpoint", "compile", "delattr", "dir", "eval", "exec", "getattr",
    "globals", "hasattr", "id", "input", "locals", "object", "open", "setattr", "super",
    "type", "vars",
}
BANNED_ATTRS = {"format", "format_map"}
SAFE_NAMES = (
    "abs all any bool callable dict divmod enumerate filter float frozenset hash int "
    "isinstance iter len list map max min next range repr reversed round set sorted str "
    "sum tuple zip ArithmeticError AssertionError AttributeError Exception IndexError "
    "KeyError LookupError NotImplementedError RuntimeError StopIteration TypeError "
    "ValueError ZeroDivisionError"
).split()


def violations(tree):
    found = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["." if node.level else (node.module or "")]
        else:
            names = []
        for name in names:
            if name.split(".")[0] not in ALLOWED_IMPORTS:
                found.append("line %d: import of %s" % (line, name))
        if isinstance(node, ast.Name) and (node.id in BANNED_NAMES or node.id.startswith("__")):
            found.append("line %d: name %s" % (line, node.id))
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in BANNED_ATTRS):
            found.append("line %d: attribute .%s" % (line, node.attr))
        if isinstance(node, ast.ClassDef):
            found.append("line %d: class definition" % line)
    return found


def safe_builtins():
    import builtins

    def limited_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or name.split(".")[0] not in ALLOWED_IMPORTS:
            raise ImportError("import of %s is not allowed" % name)
        return builtins.__import__(name, globals, locals, fromlist, level)

    table = {name: getattr(builtins, name) for name in SAFE_NAMES}
    table["print"] = lambda *args, **kwargs: None
    table["__import__"] = limited_import
    return table


# ---------------------------------------------------------------- child: one variant

def evaluate(variant):
    try:
        with open(TESTS, encoding="utf-8") as handle:
            source = handle.read()
    except OSError:
        return {"status": "no-tests", "detail": ["tests.py not found"]}
    try:
        tree = ast.parse(source, "tests.py")
    except (SyntaxError, ValueError) as error:
        return {"status": "invalid-tests", "detail": ["does not parse: %s" % error]}
    broken = violations(tree)
    if broken:
        return {"status": "invalid-tests", "detail": broken[:10]}
    namespace = {"__builtins__": safe_builtins(), "__name__": "tests"}
    try:
        exec(compile(tree, "tests.py", "exec"), namespace)
    except BaseException as error:
        return {"status": "crashed", "detail": ["module: %s" % type(error).__name__]}
    names = [n for n, v in namespace.items() if n.startswith("test_") and callable(v)]
    if not names:
        return {"status": "no-tests", "detail": ["no test_* function"]}
    make = VARIANTS[variant]
    failed, errors = [], []
    for name in names:
        try:
            namespace[name](lambda: facade(make()))
        except AssertionError:
            failed.append(name)
        except BaseException as error:
            errors.append("%s: %s" % (name, type(error).__name__))
    status = "crashed" if errors else "rejected" if failed else "accepted"
    return {"status": status, "detail": failed + errors}


def child(variant, nonce):
    real = sys.stdout
    sys.stdout = sys.stderr = io.StringIO()
    result = evaluate(variant)
    real.write(nonce + json.dumps(result) + "\n")
    real.flush()


# ---------------------------------------------------------------- parent: one batch

def run_variant(variant, deadline):
    budget = min(CHILD_TIMEOUT, deadline - time.monotonic())
    if budget <= 0:
        return {"status": "timeout", "detail": ["batch time limit"]}
    nonce = os.urandom(12).hex()
    command = [sys.executable, "-I", "-B", os.path.abspath(__file__), "--child", str(variant), nonce]
    try:
        done = subprocess.run(
            command, cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=budget
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "detail": []}
    for line in done.stdout.splitlines():
        if line.startswith(nonce):
            return json.loads(line[len(nonce):])
    return {"status": "crashed", "detail": ["process exited with %s" % done.returncode]}


def main():
    try:
        inputs = json.load(sys.stdin)
    except ValueError as error:
        sys.exit("judge: stdin is not JSON: %s" % error)
    if not isinstance(inputs, list):
        sys.exit("judge: stdin must be one JSON array")

    def known(value):
        return type(value) is int and value in VARIANTS

    deadline = time.monotonic() + BATCH_TIMEOUT

    def run_all(variants, role):
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            found = dict(zip(variants, pool.map(lambda v: run_variant(v, deadline), variants)))
        for variant in variants:
            detail = "; ".join(found[variant]["detail"][:5])
            print("judge: variant %d (%s): %s %s" % (variant, role, found[variant]["status"], detail), file=sys.stderr)
        return found

    results = run_all(list(CONTROLS), "control")
    control_status = [results[v]["status"] for v in CONTROLS]
    unusable = next((s for s in control_status if s in ("no-tests", "invalid-tests")), None)
    gate_open = all(s == "accepted" for s in control_status)
    if gate_open:  # mutants are not run at all while the gate is closed
        results.update(run_all(sorted({v for v in inputs if known(v)} - set(CONTROLS)), "mutant"))

    output = []
    for value in inputs:
        if not known(value):
            output.append("bad-input")
        elif unusable:
            output.append(unusable)
        elif value in CONTROLS or gate_open:
            output.append(results[value]["status"])
        else:
            output.append("controls-failed")
    json.dump(output, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child(int(sys.argv[2]), sys.argv[3])
    else:
        main()
