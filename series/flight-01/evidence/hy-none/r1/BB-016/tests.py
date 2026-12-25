"""Contract-based tests for the booking calendar."""

MISSING = object()


def invoke(fn, *args):
    """Call a calendar method and encode any exception as a sentinel."""
    try:
        return ("ok", fn(*args))
    except ValueError:
        return ("ve", None)
    except Exception:
        return ("err", None)


def check(got, expected):
    try:
        same = got == expected
    except Exception:
        same = False
    assert same, f"expected {expected!r}, got {got!r}"


def check_true(cond, message):
    assert cond, message


def overlaps(records, room, start, end, skip=None):
    for rec_room, rec_start, rec_end, token in records:
        if rec_room == room and token != skip and start < rec_end and rec_start < end:
            return True
    return False


def pick(which, bids):
    if which == "missing" or which >= len(bids):
        return MISSING
    return bids[which]


def trace(new_calendar, steps):
    """Replay steps against a calendar and an independent reference model."""
    cal = new_calendar()
    records = []
    bids = []
    for step in steps:
        kind = step[0]
        if kind == "book":
            _, room, start, end = step
            got = invoke(cal.book, room, start, end)
            if start >= end:
                check(got[0], "ve")
            elif overlaps(records, room, start, end):
                check(got, ("ok", None))
            else:
                check_true(got[0] == "ok" and got[1] is not None,
                           f"book should return a fresh id, got {got!r}")
                token = got[1]
                check_true(all(token != old for old in bids),
                           "booking ids must be unique for the life of a calendar")
                bids.append(token)
                records.append((room, start, end, token))
        elif kind == "cancel":
            token = pick(step[1], bids)
            got = invoke(cal.cancel, token)
            active = any(rec[3] == token for rec in records)
            check(got, ("ok", active))
            if active:
                records = [rec for rec in records if rec[3] != token]
        elif kind == "move":
            _, which, start, end = step
            token = pick(which, bids)
            got = invoke(cal.move, token, start, end)
            if start >= end:
                check(got[0], "ve")
                continue
            active = [rec for rec in records if rec[3] == token]
            if not active:
                check(got, ("ok", False))
            else:
                room = active[0][0]
                bad = overlaps(records, room, start, end, skip=token)
                check(got, ("ok", not bad))
                if not bad:
                    records = [
                        (rec[0], start, end, rec[3]) if rec[3] == token else rec
                        for rec in records
                    ]
        elif kind == "is_free":
            _, room, start, end = step
            got = invoke(cal.is_free, room, start, end)
            if start >= end:
                check(got[0], "ve")
            else:
                check(got, ("ok", not overlaps(records, room, start, end)))
        elif kind == "bookings":
            room = step[1]
            got = invoke(cal.bookings, room)
            expected = sorted((s, e, token) for r, s, e, token in records if r == room)
            check(got, ("ok", expected))
    return cal, records, bids


def generated_steps(count, seed, rooms):
    state = seed
    steps = []
    for _ in range(count):
        state = (1103515245 * state + 12345) % 2147483648
        a = state % 30 - 10
        state = (1103515245 * state + 12345) % 2147483648
        b = a + 1 + state % 10
        state = (1103515245 * state + 12345) % 2147483648
        room = rooms[state % len(rooms)]
        state = (1103515245 * state + 12345) % 2147483648
        op = state % 9
        if op in (0, 1):
            steps.append(("book", room, a, b))
        elif op == 2:
            steps.append(("book", room, b, b))
        elif op == 3:
            steps.append(("is_free", room, a, b))
        elif op == 4:
            steps.append(("bookings", room))
        elif op == 5:
            steps.append(("cancel", state % 6))
        elif op == 6:
            steps.append(("cancel", "missing"))
        elif op == 7:
            steps.append(("move", state % 6, a, b))
        else:
            steps.append(("move", state % 6, b, a - 1))
    return steps


def test_invalid_intervals_raise_before_anything_else(new_calendar):
    trace(new_calendar, [
        ("book", "a", 5, 5),
        ("book", "a", 9, 4),
        ("book", "a", -3, -3),
        ("is_free", "a", 5, 5),
        ("is_free", "a", 8, 2),
        ("move", "missing", 5, 5),
        ("move", "missing", 8, 2),
        ("bookings", "a"),
        ("book", "a", 0, 10),
        ("book", "a", 20, 30),
        ("is_free", "a", 5, 5),
        ("move", 0, 10, 10),
        ("move", 0, 12, 11),
        ("move", "missing", 1, 1),
        ("bookings", "a"),
        ("cancel", 0),
        ("move", 0, 4, 4),
        ("bookings", "a"),
    ])


def test_back_to_back_and_gap_boundaries(new_calendar):
    trace(new_calendar, [
        ("book", "a", 0, 5),
        ("book", "a", 5, 10),
        ("book", "a", 10, 15),
        ("book", "a", -5, 0),
        ("book", "a", 4, 6),
        ("book", "a", 0, 15),
        ("book", "a", 15, 15),
        ("is_free", "a", -5, 15),
        ("is_free", "a", 15, 16),
        ("is_free", "a", 4, 5),
        ("is_free", "a", 5, 6),
        ("is_free", "a", 9, 10),
        ("bookings", "a"),
    ])


def test_overlap_shapes_and_containment(new_calendar):
    trace(new_calendar, [
        ("book", "a", 10, 20),
        ("book", "a", 10, 20),
        ("book", "a", 5, 10),
        ("book", "a", 20, 25),
        ("book", "a", 0, 11),
        ("book", "a", 19, 30),
        ("book", "a", 12, 18),
        ("book", "a", 9, 21),
        ("is_free", "a", 0, 10),
        ("is_free", "a", 10, 20),
        ("is_free", "a", 20, 25),
        ("is_free", "a", 0, 25),
        ("bookings", "a"),
    ])


def test_cancel_frees_and_ids_are_not_reused(new_calendar):
    steps = []
    for i in range(12):
        steps.append(("book", "a", 100 * i, 100 * i + 10))
        steps.append(("cancel", i))
        steps.append(("cancel", i))
        steps.append(("book", "a", 100 * i, 100 * i + 10))
        steps.append(("is_free", "a", 100 * i, 100 * i + 10))
    steps.append(("cancel", "missing"))
    steps.append(("bookings", "a"))
    trace(new_calendar, steps)


def test_move_conflicts_only_with_other_active_bookings(new_calendar):
    trace(new_calendar, [
        ("book", "a", 0, 10),
        ("book", "a", 20, 30),
        ("move", 0, 2, 8),
        ("bookings", "a"),
        ("move", 0, 5, 25),
        ("bookings", "a"),
        ("move", 0, 10, 20),
        ("bookings", "a"),
        ("move", 0, 30, 40),
        ("bookings", "a"),
        ("move", 1, 0, 10),
        ("move", 1, 10, 20),
        ("bookings", "a"),
        ("cancel", 1),
        ("move", 1, 0, 5),
        ("move", 0, 0, 5),
        ("bookings", "a"),
    ])


def test_rooms_are_independent(new_calendar):
    trace(new_calendar, [
        ("book", "a", 0, 10),
        ("book", "b", 0, 10),
        ("book", "c", 0, 10),
        ("book", "a", 1, 2),
        ("is_free", "b", 1, 2),
        ("is_free", "c", 0, 10),
        ("move", 0, 5, 15),
        ("bookings", "a"),
        ("bookings", "b"),
        ("bookings", "c"),
        ("cancel", 1),
        ("bookings", "a"),
        ("bookings", "b"),
        ("book", "b", 0, 10),
        ("bookings", "b"),
        ("bookings", "empty"),
    ])


def test_bookings_returns_a_fresh_sorted_list(new_calendar):
    cal, records, bids = trace(new_calendar, [
        ("book", "a", 30, 40),
        ("book", "a", 0, 10),
        ("book", "b", 5, 6),
        ("book", "a", 10, 20),
        ("bookings", "a"),
    ])
    expected = ("ok", sorted((s, e, token) for r, s, e, token in records if r == "a"))
    got = invoke(cal.bookings, "a")
    check(got, expected)
    if got[0] == "ok" and isinstance(got[1], list):
        got[1].append((999, 1000, "junk"))
        got[1].clear()
        check(invoke(cal.bookings, "a"), expected)


def test_is_free_and_failed_operations_do_not_mutate(new_calendar):
    cal, records, bids = trace(new_calendar, [
        ("book", "a", 10, 20),
        ("book", "a", 30, 40),
        ("cancel", 0),
        ("book", "a", 10, 20),
        ("move", 0, 12, 18),
        ("book", "a", 35, 38),
    ])
    snapshot = ("ok", sorted((s, e, token) for r, s, e, token in records if r == "a"))
    for room, start, end in [
        ("a", -100, 100), ("a", 10, 20), ("a", 20, 30), ("b", 0, 100),
    ]:
        invoke(cal.is_free, room, start, end)
        check(invoke(cal.bookings, "a"), snapshot)
    invoke(cal.cancel, MISSING)
    invoke(cal.move, MISSING, 0, 5)
    invoke(cal.book, "a", 12, 13)
    check(invoke(cal.bookings, "a"), snapshot)


def test_generated_trace_one(new_calendar):
    trace(new_calendar, generated_steps(160, 20240517, ("alpha", "beta")))


def test_generated_trace_two(new_calendar):
    trace(new_calendar, generated_steps(160, 987654321, ("x",)))


def test_generated_trace_three(new_calendar):
    trace(new_calendar, generated_steps(200, 424242, ("r1", "r2", "r3")))
