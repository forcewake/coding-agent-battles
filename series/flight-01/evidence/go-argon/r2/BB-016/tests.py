"""Behavioural test suite for the room booking calendar contract."""


def run_step(fn, *args):
    ok = False
    result = None
    try:
        result = fn(*args)
        ok = True
    except Exception:
        ok = False
    assert ok
    return result


def assert_value_error(fn, *args):
    raised = False
    try:
        fn(*args)
    except ValueError:
        raised = True
    except Exception:
        raised = False
    assert raised


def make_foreign_token(new_calendar):
    other = run_step(new_calendar)
    token = None
    for idx in range(8):
        token = run_step(other.book, "spare", idx * 10, idx * 10 + 5)
        assert token is not None
    return token


def test_basic_book_and_queries(new_calendar):
    cal = run_step(new_calendar)
    assert run_step(cal.bookings, "atlas") == []
    assert run_step(cal.is_free, "atlas", 9, 10) is True
    assert run_step(cal.is_free, "atlas", 9, 10) is True
    assert run_step(cal.bookings, "atlas") == []

    b1 = run_step(cal.book, "atlas", 9, 10)
    assert b1 is not None
    assert run_step(cal.is_free, "atlas", 9, 10) is False
    assert run_step(cal.is_free, "atlas", 8, 9) is True
    assert run_step(cal.is_free, "atlas", 10, 11) is True
    assert run_step(cal.bookings, "atlas") == [(9, 10, b1)]


def test_half_open_boundaries_zero_negative_and_unit_slots(new_calendar):
    cal = run_step(new_calendar)
    b_mid = run_step(cal.book, "atlas", 10, 20)
    assert b_mid is not None

    assert run_step(cal.is_free, "atlas", 20, 30) is True
    assert run_step(cal.is_free, "atlas", 0, 10) is True
    b_right = run_step(cal.book, "atlas", 20, 30)
    b_left = run_step(cal.book, "atlas", 0, 10)
    assert b_right is not None
    assert b_left is not None

    assert run_step(cal.is_free, "atlas", -10, 0) is True
    b_neg = run_step(cal.book, "atlas", -10, 0)
    assert b_neg is not None

    b_far = run_step(cal.book, "atlas", 35, 40)
    assert b_far is not None
    assert run_step(cal.is_free, "atlas", 30, 35) is True
    assert run_step(cal.is_free, "atlas", 29, 35) is False
    assert run_step(cal.is_free, "atlas", 30, 36) is False
    b_gap = run_step(cal.book, "atlas", 30, 35)
    assert b_gap is not None

    b_u1 = run_step(cal.book, "atlas", 40, 41)
    b_u2 = run_step(cal.book, "atlas", 41, 42)
    assert b_u1 is not None
    assert b_u2 is not None
    assert run_step(cal.is_free, "atlas", 40, 41) is False
    assert run_step(cal.is_free, "atlas", 41, 42) is False
    assert run_step(cal.is_free, "atlas", 42, 43) is True

    assert run_step(cal.bookings, "atlas") == [
        (-10, 0, b_neg),
        (0, 10, b_left),
        (10, 20, b_mid),
        (20, 30, b_right),
        (30, 35, b_gap),
        (35, 40, b_far),
        (40, 41, b_u1),
        (41, 42, b_u2),
    ]


def test_overlap_shapes_and_multi_interval_search(new_calendar):
    cal = run_step(new_calendar)
    # Book a different room first to catch premature loop breaks on room mismatch.
    b_noise = run_step(cal.book, "zephyr", 100, 110)
    assert b_noise is not None

    b1 = run_step(cal.book, "atlas", 10, 20)
    b2 = run_step(cal.book, "atlas", 30, 40)
    b3 = run_step(cal.book, "atlas", 50, 60)
    bu = run_step(cal.book, "atlas", 70, 71)
    assert b1 is not None and b2 is not None and b3 is not None and bu is not None

    overlaps = [
        (10, 20),
        (5, 11),
        (19, 25),
        (10, 15),
        (15, 20),
        (10, 25),
        (5, 20),
        (12, 18),
        (5, 25),
        (9, 21),
        (30, 35),
        (30, 40),
        (30, 45),
        (25, 31),
        (39, 45),
        (32, 38),
        (25, 45),
        (20, 31),
        (19, 30),
        (50, 60),
        (45, 51),
        (59, 65),
        (52, 58),
        (48, 62),
        (25, 55),
        (15, 55),
        (0, 80),
        (70, 71),
        (69, 71),
        (70, 72),
        (69, 72),
    ]
    for s, e in overlaps:
        assert run_step(cal.is_free, "atlas", s, e) is False
        assert run_step(cal.book, "atlas", s, e) is None

    assert run_step(cal.is_free, "atlas", 20, 30) is True
    assert run_step(cal.is_free, "atlas", 40, 50) is True
    assert run_step(cal.is_free, "atlas", 60, 70) is True
    assert run_step(cal.is_free, "atlas", 71, 75) is True
    assert run_step(cal.is_free, "atlas", 100, 110) is True
    assert run_step(cal.bookings, "atlas") == [
        (10, 20, b1),
        (30, 40, b2),
        (50, 60, b3),
        (70, 71, bu),
    ]


def test_room_isolation_and_empty_room_names(new_calendar):
    cal = run_step(new_calendar)
    b_a = run_step(cal.book, "atlas", 9, 15)
    b_b = run_step(cal.book, "boreas", 9, 15)
    b_cap = run_step(cal.book, "Atlas", 9, 15)
    b_empty = run_step(cal.book, "", 9, 15)
    assert b_a is not None
    assert b_b is not None
    assert b_cap is not None
    assert b_empty is not None

    assert run_step(cal.is_free, "zephyr", 9, 15) is True
    assert run_step(cal.bookings, "zephyr") == []
    assert run_step(cal.bookings, "atlas") == [(9, 15, b_a)]
    assert run_step(cal.bookings, "boreas") == [(9, 15, b_b)]
    assert run_step(cal.bookings, "Atlas") == [(9, 15, b_cap)]
    assert run_step(cal.bookings, "") == [(9, 15, b_empty)]

    assert run_step(cal.cancel, b_a) is True
    assert run_step(cal.is_free, "atlas", 9, 15) is True
    assert run_step(cal.is_free, "boreas", 9, 15) is False
    assert run_step(cal.is_free, "Atlas", 9, 15) is False
    assert run_step(cal.is_free, "", 9, 15) is False
    assert run_step(cal.bookings, "atlas") == []
    assert run_step(cal.bookings, "boreas") == [(9, 15, b_b)]


def test_cancel_lifecycle_and_slot_reuse(new_calendar):
    cal = run_step(new_calendar)
    foreign = make_foreign_token(new_calendar)
    assert run_step(cal.cancel, foreign) is False

    b1 = run_step(cal.book, "atlas", 10, 20)
    b2 = run_step(cal.book, "atlas", 20, 30)
    b3 = run_step(cal.book, "atlas", 30, 40)
    assert b1 is not None and b2 is not None and b3 is not None

    assert run_step(cal.cancel, b2) is True
    assert run_step(cal.cancel, b2) is False
    assert run_step(cal.is_free, "atlas", 20, 30) is True
    assert run_step(cal.is_free, "atlas", 10, 20) is False
    assert run_step(cal.is_free, "atlas", 30, 40) is False
    assert run_step(cal.bookings, "atlas") == [(10, 20, b1), (30, 40, b3)]

    b4 = run_step(cal.book, "atlas", 20, 30)
    assert b4 is not None
    assert b4 != b2
    assert run_step(cal.bookings, "atlas") == [(10, 20, b1), (20, 30, b4), (30, 40, b3)]


def test_move_self_overlap_noop_and_old_slot_release(new_calendar):
    cal = run_step(new_calendar)
    b1 = run_step(cal.book, "atlas", 10, 20)
    assert b1 is not None

    # Moving to identical interval succeeds and keeps booking active.
    assert run_step(cal.move, b1, 10, 20) is True
    assert run_step(cal.bookings, "atlas") == [(10, 20, b1)]
    assert run_step(cal.is_free, "atlas", 10, 20) is False

    # Shrinking inside old interval releases both trimmed ends.
    assert run_step(cal.move, b1, 12, 18) is True
    assert run_step(cal.is_free, "atlas", 10, 12) is True
    assert run_step(cal.is_free, "atlas", 18, 20) is True
    assert run_step(cal.is_free, "atlas", 12, 18) is False

    # Expanding across old interval succeeds.
    assert run_step(cal.move, b1, 8, 22) is True
    assert run_step(cal.is_free, "atlas", 8, 22) is False

    # Partial shifts right and left release the vacated halves.
    assert run_step(cal.move, b1, 15, 25) is True
    assert run_step(cal.is_free, "atlas", 8, 15) is True
    assert run_step(cal.is_free, "atlas", 15, 25) is False

    assert run_step(cal.move, b1, -5, 0) is True
    assert run_step(cal.is_free, "atlas", 15, 25) is True
    assert run_step(cal.move, b1, 0, 5) is True
    assert run_step(cal.is_free, "atlas", -5, 0) is True

    # Old vacated interval can be booked again, and snug move between neighbours works.
    b_left = run_step(cal.book, "atlas", 10, 15)
    b_right = run_step(cal.book, "atlas", 25, 30)
    assert b_left is not None and b_right is not None
    assert run_step(cal.move, b1, 15, 25) is True
    assert run_step(cal.is_free, "atlas", 0, 5) is True
    assert run_step(cal.bookings, "atlas") == [
        (10, 15, b_left),
        (15, 25, b1),
        (25, 30, b_right),
    ]


def test_move_conflicts_atomicity_and_inactive_ids(new_calendar):
    cal = run_step(new_calendar)
    foreign = make_foreign_token(new_calendar)

    # Book another room first so "atlas" is not first in insertion order.
    b_other = run_step(cal.book, "boreas", 20, 30)
    b1 = run_step(cal.book, "atlas", 10, 20)
    b2 = run_step(cal.book, "atlas", 30, 40)
    b3 = run_step(cal.book, "atlas", 50, 60)
    assert b_other is not None and b1 is not None and b2 is not None and b3 is not None

    # Another room's booking at [20, 30) must not block moving b1 in "atlas".
    assert run_step(cal.move, b1, 20, 30) is True
    assert run_step(cal.bookings, "boreas") == [(20, 30, b_other)]
    assert run_step(cal.move, b1, 10, 20) is True

    bad_targets_for_b1 = [
        (30, 40),
        (30, 35),
        (30, 45),
        (35, 40),
        (32, 38),
        (25, 45),
        (29, 31),
        (39, 41),
        (15, 31),
        (10, 35),
        (50, 60),
        (45, 51),
        (59, 65),
        (52, 58),
        (48, 62),
        (25, 55),
        (5, 65),
    ]
    for s, e in bad_targets_for_b1:
        assert run_step(cal.move, b1, s, e) is False
        assert run_step(cal.bookings, "atlas") == [
            (10, 20, b1),
            (30, 40, b2),
            (50, 60, b3),
        ]
        assert run_step(cal.is_free, "atlas", 10, 20) is False
        assert run_step(cal.is_free, "atlas", 20, 30) is True

    # Also test moving b3 leftward into b1 (self-overlap + earlier booking conflict too).
    for s, e in [(10, 20), (15, 25), (35, 55)]:
        assert run_step(cal.move, b3, s, e) is False
        assert run_step(cal.bookings, "atlas") == [
            (10, 20, b1),
            (30, 40, b2),
            (50, 60, b3),
        ]

    # Unknown and cancelled booking ids return False and leave state untouched.
    assert run_step(cal.move, foreign, 70, 80) is False
    assert run_step(cal.is_free, "atlas", 70, 80) is True

    assert run_step(cal.cancel, b2) is True
    assert run_step(cal.move, b2, 30, 40) is False
    assert run_step(cal.move, b2, 70, 80) is False
    assert run_step(cal.is_free, "atlas", 30, 40) is True
    assert run_step(cal.is_free, "atlas", 70, 80) is True
    assert run_step(cal.bookings, "atlas") == [(10, 20, b1), (50, 60, b3)]


def test_bookings_sorting_after_moves_and_new_list_copy(new_calendar):
    cal = run_step(new_calendar)

    b30 = run_step(cal.book, "atlas", 30, 40)
    b5 = run_step(cal.book, "atlas", 5, 8)
    b10 = run_step(cal.book, "atlas", 10, 15)
    bneg = run_step(cal.book, "atlas", -12, -4)
    b0 = run_step(cal.book, "atlas", 0, 5)
    b100 = run_step(cal.book, "atlas", 100, 110)

    expected = [
        (-12, -4, bneg),
        (0, 5, b0),
        (5, 8, b5),
        (10, 15, b10),
        (30, 40, b30),
        (100, 110, b100),
    ]
    snap1 = run_step(cal.bookings, "atlas")
    snap2 = run_step(cal.bookings, "atlas")
    assert snap1 == expected
    assert snap2 == expected
    assert snap1 is not snap2

    run_step(snap1.clear)
    run_step(snap2.append, (999, 1000, b5))
    assert run_step(cal.bookings, "atlas") == expected

    empty_a = run_step(cal.bookings, "spare_room")
    empty_b = run_step(cal.bookings, "spare_room")
    assert empty_a == []
    assert empty_b == []
    assert empty_a is not empty_b
    run_step(empty_a.append, (1, 2, b5))
    assert run_step(cal.bookings, "spare_room") == []

    # Moving bookings past each other must keep bookings(room) ordered by start.
    assert run_step(cal.move, b5, 50, 60) is True
    assert run_step(cal.move, b100, -30, -20) is True
    assert run_step(cal.bookings, "atlas") == [
        (-30, -20, b100),
        (-12, -4, bneg),
        (0, 5, b0),
        (10, 15, b10),
        (30, 40, b30),
        (50, 60, b5),
    ]


def test_value_error_precedence_and_no_side_effects(new_calendar):
    cal = run_step(new_calendar)
    foreign = make_foreign_token(new_calendar)

    bad_ranges = [(5, 5), (0, 0), (-4, -4), (10, 5), (0, -1), (-2, -8)]
    for s, e in bad_ranges:
        assert_value_error(cal.book, "atlas", s, e)
        assert_value_error(cal.is_free, "atlas", s, e)
        assert_value_error(cal.move, foreign, s, e)
    assert run_step(cal.bookings, "atlas") == []

    # Active booking [5, 20) overlaps inverted pairs like (15, 10) if start < e and s < end
    # were evaluated before checking start >= end.
    b1 = run_step(cal.book, "atlas", 5, 20)
    b2 = run_step(cal.book, "atlas", 30, 40)
    b_dead = run_step(cal.book, "atlas", 50, 60)
    assert b1 is not None and b2 is not None and b_dead is not None
    assert run_step(cal.cancel, b_dead) is True

    tricky_ranges = [(10, 10), (15, 10), (5, 5), (20, 20), (35, 35), (38, 32), (0, 0), (4, -1)]
    for s, e in tricky_ranges:
        assert_value_error(cal.book, "atlas", s, e)
        assert_value_error(cal.is_free, "atlas", s, e)
        assert_value_error(cal.move, b1, s, e)
        assert_value_error(cal.move, b_dead, s, e)
        assert_value_error(cal.move, foreign, s, e)

    assert run_step(cal.bookings, "atlas") == [(5, 20, b1), (30, 40, b2)]
    assert run_step(cal.is_free, "atlas", 5, 20) is False
    assert run_step(cal.is_free, "atlas", 30, 40) is False
    assert run_step(cal.is_free, "atlas", 50, 60) is True


def test_unique_ids_never_reused_and_independent_instances(new_calendar):
    cal1 = run_step(new_calendar)
    cal2 = run_step(new_calendar)
    seen = set()
    issued = 0

    b1 = run_step(cal1.book, "atlas", 10, 20)
    b2 = run_step(cal1.book, "atlas", 20, 30)
    b3 = run_step(cal1.book, "boreas", 10, 20)
    for tok in [b1, b2, b3]:
        assert tok is not None
        run_step(seen.add, tok)
        issued += 1
    assert len(seen) == issued

    # Second calendar instance must be completely unaffected by cal1.
    assert run_step(cal2.is_free, "atlas", 10, 20) is True
    assert run_step(cal2.bookings, "atlas") == []
    c2_b = run_step(cal2.book, "atlas", 10, 20)
    assert c2_b is not None
    assert run_step(cal2.cancel, c2_b) is True
    assert run_step(cal1.is_free, "atlas", 10, 20) is False

    # Cancel b1 while b2 and b3 remain active (catches len(active)+1 collision).
    assert run_step(cal1.cancel, b1) is True
    b4 = run_step(cal1.book, "atlas", 10, 20)
    assert b4 is not None
    run_step(seen.add, b4)
    issued += 1
    assert len(seen) == issued
    assert run_step(cal1.bookings, "atlas") == [(10, 20, b4), (20, 30, b2)]
    assert run_step(cal1.bookings, "boreas") == [(10, 20, b3)]

    # Cancel everything so calendar becomes completely empty, then book again.
    assert run_step(cal1.cancel, b2) is True
    assert run_step(cal1.cancel, b3) is True
    assert run_step(cal1.cancel, b4) is True
    assert run_step(cal1.bookings, "atlas") == []
    assert run_step(cal1.bookings, "boreas") == []

    for idx in range(5):
        tok_a = run_step(cal1.book, "atlas", idx * 4, idx * 4 + 2)
        tok_b = run_step(cal1.book, "boreas", idx * 4, idx * 4 + 2)
        assert tok_a is not None and tok_b is not None
        run_step(seen.add, tok_a)
        run_step(seen.add, tok_b)
        issued += 2
        assert len(seen) == issued
