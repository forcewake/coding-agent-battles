"""Behavioural test suite for the room booking calendar contract."""


def expect_value_error(fn, *args):
    raised = False
    try:
        fn(*args)
    except ValueError:
        raised = True
    except Exception:
        assert False, "expected ValueError but got another exception"
    assert raised, "expected ValueError to be raised"


def sort_by_start(entries):
    return sorted(entries, key=lambda item: item[0])


def mint_unknown_token(new_calendar, excluded, room):
    other = new_calendar()
    limit = len(excluded) + 2
    for idx in range(limit):
        tok = other.book(room, idx * 2, idx * 2 + 1)
        assert tok is not None
        if tok not in excluded:
            return tok
    assert False, "unable to mint unknown token"


def test_empty_and_readonly_queries(new_calendar):
    try:
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        assert cal.bookings("") == []
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", -20, 0) is True
        assert cal.bookings("atlas") == []
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_empty_and_readonly_queries"


def test_invalid_intervals_raise_value_error_and_preserve_state(new_calendar):
    try:
        cal = new_calendar()
        empty_set = {x for x in ()}
        foreign_empty = mint_unknown_token(new_calendar, empty_set, "atlas")

        for s, e in ((5, 5), (6, 5), (0, 0), (0, -1), (-3, -3), (-2, -5)):
            expect_value_error(cal.book, "atlas", s, e)
            expect_value_error(cal.is_free, "atlas", s, e)
            expect_value_error(cal.move, foreign_empty, s, e)

        assert cal.bookings("atlas") == []

        b1 = cal.book("atlas", 10, 20)
        assert b1 is not None
        foreign_active = mint_unknown_token(new_calendar, {b1}, "atlas")
        foreign_unseen_room = mint_unknown_token(new_calendar, {b1}, "zeus")

        for s, e in ((10, 10), (15, 15), (20, 20), (15, 10), (25, 5), (0, 0), (3, -2)):
            expect_value_error(cal.book, "atlas", s, e)
            expect_value_error(cal.is_free, "atlas", s, e)
            expect_value_error(cal.move, b1, s, e)
            expect_value_error(cal.move, foreign_active, s, e)
            expect_value_error(cal.move, foreign_unseen_room, s, e)

        assert cal.bookings("atlas") == [(10, 20, b1)]
        assert cal.is_free("atlas", 10, 20) is False

        assert cal.cancel(b1) is True
        for s, e in ((10, 10), (12, 8), (0, 0), (-1, -5)):
            expect_value_error(cal.move, b1, s, e)
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 10, 20) is True
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_invalid_intervals_raise_value_error_and_preserve_state"


def test_half_open_boundaries_and_overlap_shapes(new_calendar):
    try:
        cal = new_calendar()
        b_mid = cal.book("atlas", 10, 20)
        assert b_mid is not None

        for s, e in ((0, 5), (5, 10), (9, 10), (20, 21), (20, 25), (25, 30)):
            assert cal.is_free("atlas", s, e) is True

        overlapping = (
            (10, 20),
            (10, 11),
            (19, 20),
            (12, 18),
            (14, 15),
            (5, 25),
            (9, 21),
            (5, 11),
            (9, 11),
            (19, 25),
            (19, 21),
            (10, 15),
            (10, 25),
            (15, 20),
            (5, 20),
        )
        for s, e in overlapping:
            assert cal.is_free("atlas", s, e) is False
            assert cal.book("atlas", s, e) is None

        assert cal.bookings("atlas") == [(10, 20, b_mid)]

        b_left = cal.book("atlas", 5, 10)
        b_right = cal.book("atlas", 20, 25)
        assert b_left is not None
        assert b_right is not None
        assert cal.bookings("atlas") == [(5, 10, b_left), (10, 20, b_mid), (20, 25, b_right)]

        for s, e in ((9, 11), (19, 21), (5, 25), (4, 6), (24, 26)):
            assert cal.is_free("atlas", s, e) is False
            assert cal.book("atlas", s, e) is None

        assert cal.is_free("atlas", 0, 5) is True
        assert cal.is_free("atlas", 25, 30) is True
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_half_open_boundaries_and_overlap_shapes"


def test_negative_zero_and_large_times_and_gaps(new_calendar):
    try:
        cal = new_calendar()
        b1 = cal.book("r", 20, 30)
        b2 = cal.book("r", 40, 50)
        assert b1 is not None and b2 is not None

        assert cal.is_free("r", 0, 10) is True
        assert cal.is_free("r", 10, 20) is True
        b0 = cal.book("r", -10, 0)
        b_zero = cal.book("r", 0, 20)
        assert b0 is not None and b_zero is not None

        assert cal.is_free("r", 30, 40) is True
        assert cal.is_free("r", 32, 38) is True
        assert cal.is_free("r", 29, 40) is False
        assert cal.is_free("r", 30, 41) is False
        assert cal.is_free("r", 29, 41) is False
        assert cal.book("r", 29, 35) is None
        assert cal.book("r", 35, 41) is None

        b_gap = cal.book("r", 30, 40)
        assert b_gap is not None
        assert cal.is_free("r", 30, 40) is False

        b_far = cal.book("r", 1000000, 1000005)
        b_neg = cal.book("r", -1000005, -1000000)
        assert b_far is not None and b_neg is not None
        assert cal.is_free("r", 1000000, 1000005) is False
        assert cal.is_free("r", 1000005, 1000010) is True
        assert cal.is_free("r", -1000010, -1000005) is True

        expected = [
            (-1000005, -1000000, b_neg),
            (-10, 0, b0),
            (0, 20, b_zero),
            (20, 30, b1),
            (30, 40, b_gap),
            (40, 50, b2),
            (1000000, 1000005, b_far),
        ]
        assert cal.bookings("r") == expected
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_negative_zero_and_large_times_and_gaps"


def test_rooms_are_isolated_and_case_sensitive(new_calendar):
    try:
        cal = new_calendar()
        rooms = ("atlas", "Atlas", "atlas ", "", "zeus")
        tokens = []
        for room in rooms:
            assert cal.is_free(room, 10, 20) is True
            tok = cal.book(room, 10, 20)
            assert tok is not None
            tokens.append(tok)
            assert cal.is_free(room, 10, 20) is False
            assert cal.bookings(room) == [(10, 20, tok)]

        unique_tokens = {t for t in tokens}
        assert len(unique_tokens) == len(rooms)

        assert cal.cancel(tokens[0]) is True
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.bookings("atlas") == []
        for idx in range(1, len(rooms)):
            room = rooms[idx]
            tok = tokens[idx]
            assert cal.is_free(room, 10, 20) is False
            assert cal.bookings(room) == [(10, 20, tok)]
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_rooms_are_isolated_and_case_sensitive"


def test_cancel_and_unique_non_reused_ids(new_calendar):
    try:
        cal = new_calendar()
        empty_set = {x for x in ()}
        foreign_a = mint_unknown_token(new_calendar, empty_set, "atlas")
        foreign_b = mint_unknown_token(new_calendar, empty_set, "zeus")

        assert cal.cancel(foreign_a) is False
        assert cal.cancel(foreign_b) is False

        seen = {x for x in ()}
        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 20, 30)
        b3 = cal.book("zeus", 10, 20)
        for tok in (b1, b2, b3):
            assert tok is not None
            assert tok not in seen
            seen.add(tok)

        foreign_c = mint_unknown_token(new_calendar, seen, "atlas")
        foreign_d = mint_unknown_token(new_calendar, seen, "mars")
        assert cal.cancel(foreign_c) is False
        assert cal.cancel(foreign_d) is False

        assert cal.cancel(b1) is True
        assert cal.cancel(b1) is False
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.bookings("atlas") == [(20, 30, b2)]
        assert cal.bookings("zeus") == [(10, 20, b3)]

        b4 = cal.book("atlas", 10, 20)
        assert b4 is not None
        assert b4 not in seen
        seen.add(b4)

        assert cal.cancel(b1) is False
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.bookings("atlas") == [(10, 20, b4), (20, 30, b2)]

        assert cal.cancel(b2) is True
        assert cal.cancel(b3) is True
        assert cal.cancel(b4) is True
        assert cal.bookings("atlas") == []
        assert cal.bookings("zeus") == []

        b5 = cal.book("atlas", 10, 20)
        assert b5 is not None
        assert b5 not in seen
        seen.add(b5)
        assert len(seen) == 5
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_cancel_and_unique_non_reused_ids"


def test_move_semantics_self_overlap_and_reordering(new_calendar):
    try:
        cal = new_calendar()
        empty_set = {x for x in ()}
        foreign_initial = mint_unknown_token(new_calendar, empty_set, "zeus")

        assert cal.move(foreign_initial, 1, 5) is False
        assert cal.bookings("atlas") == []
        assert cal.bookings("zeus") == []

        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 30, 40)
        b_other_room = cal.book("zeus", 15, 25)
        assert b1 is not None and b2 is not None and b_other_room is not None

        foreign_after = mint_unknown_token(new_calendar, {b1, b2, b_other_room}, "atlas")
        assert cal.move(foreign_after, 50, 60) is False

        assert cal.move(b1, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, b1), (30, 40, b2)]

        assert cal.move(b1, 12, 18) is True
        assert cal.is_free("atlas", 10, 12) is True
        assert cal.is_free("atlas", 18, 20) is True
        assert cal.is_free("atlas", 12, 18) is False

        assert cal.move(b1, 10, 20) is True
        assert cal.is_free("atlas", 10, 20) is False

        assert cal.move(b1, 15, 25) is True
        assert cal.is_free("atlas", 10, 15) is True
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.bookings("zeus") == [(15, 25, b_other_room)]

        assert cal.move(b1, 20, 30) is True
        assert cal.is_free("atlas", 15, 20) is True
        assert cal.bookings("atlas") == [(20, 30, b1), (30, 40, b2)]

        assert cal.move(b1, 25, 35) is False
        assert cal.bookings("atlas") == [(20, 30, b1), (30, 40, b2)]
        assert cal.is_free("atlas", 20, 30) is False
        assert cal.is_free("atlas", 15, 20) is True

        for s, e in ((30, 40), (32, 38), (28, 42), (35, 45), (20, 31)):
            assert cal.move(b1, s, e) is False
            assert cal.bookings("atlas") == [(20, 30, b1), (30, 40, b2)]

        assert cal.move(b1, 50, 60) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.bookings("atlas") == [(30, 40, b2), (50, 60, b1)]

        assert cal.move(b1, 0, 10) is True
        assert cal.is_free("atlas", 50, 60) is True
        assert cal.bookings("atlas") == [(0, 10, b1), (30, 40, b2)]

        b3 = cal.book("atlas", 20, 30)
        b4 = cal.book("atlas", 50, 60)
        assert b3 is not None and b4 is not None
        assert cal.bookings("atlas") == [
            (0, 10, b1),
            (20, 30, b3),
            (30, 40, b2),
            (50, 60, b4),
        ]

        assert cal.cancel(b1) is True
        assert cal.move(b1, 0, 10) is False
        assert cal.move(b1, 70, 80) is False
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 70, 80) is True
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_move_semantics_self_overlap_and_reordering"


def test_bookings_returns_fresh_sorted_list_copy(new_calendar):
    try:
        cal = new_calendar()
        empty_a = cal.bookings("atlas")
        empty_b = cal.bookings("atlas")
        assert empty_a == []
        assert empty_a is not empty_b
        empty_a.append((1, 2, "tamper"))
        assert cal.bookings("atlas") == []

        b3 = cal.book("atlas", 30, 35)
        b1 = cal.book("atlas", 5, 10)
        b4 = cal.book("atlas", 40, 50)
        b2 = cal.book("atlas", 15, 25)
        assert b1 is not None and b2 is not None and b3 is not None and b4 is not None

        expected = [(5, 10, b1), (15, 25, b2), (30, 35, b3), (40, 50, b4)]
        snap1 = cal.bookings("atlas")
        snap2 = cal.bookings("atlas")
        assert snap1 == expected
        assert snap2 == expected
        assert snap1 is not snap2

        snap1.reverse()
        snap1.pop()
        snap2.clear()
        assert cal.bookings("atlas") == expected
        assert cal.is_free("atlas", 5, 10) is False
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_bookings_returns_fresh_sorted_list_copy"


def test_separate_calendar_instances_are_independent(new_calendar):
    try:
        cal1 = new_calendar()
        cal2 = new_calendar()

        b1 = cal1.book("atlas", 10, 20)
        assert b1 is not None

        assert cal2.is_free("atlas", 10, 20) is True
        assert cal2.bookings("atlas") == []
        assert cal2.cancel(b1) is False
        assert cal2.move(b1, 30, 40) is False

        assert cal1.is_free("atlas", 10, 20) is False
        assert cal1.bookings("atlas") == [(10, 20, b1)]

        b2 = cal2.book("atlas", 10, 20)
        assert b2 is not None
        assert cal1.bookings("atlas") == [(10, 20, b1)]
        assert cal2.bookings("atlas") == [(10, 20, b2)]
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_separate_calendar_instances_are_independent"


def test_deterministic_randomized_oracle(new_calendar):
    try:
        cal = new_calendar()
        active = {}
        history = []
        seen_tokens = {x for x in ()}
        rooms = ("alpha", "beta", "gamma")
        seed = 123456789

        for step in range(350):
            seed = (seed * 1103515245 + 12345) % 2147483648
            op = seed % 6
            seed = (seed * 1103515245 + 12345) % 2147483648
            room = rooms[seed % 3]
            seed = (seed * 1103515245 + 12345) % 2147483648
            start = (seed % 41) - 15
            seed = (seed * 1103515245 + 12345) % 2147483648
            span = (seed % 12) - 2
            end = start + span

            if op in (0, 1):
                if start >= end:
                    expect_value_error(cal.book, room, start, end)
                else:
                    conflict = False
                    for r, s, e in active.values():
                        if r == room and start < e and s < end:
                            conflict = True
                            break
                    res = cal.book(room, start, end)
                    if conflict:
                        assert res is None
                    else:
                        assert res is not None
                        assert res not in seen_tokens
                        seen_tokens.add(res)
                        active[res] = (room, start, end)
                        history.append(res)
            elif op == 2:
                if start >= end:
                    expect_value_error(cal.is_free, room, start, end)
                else:
                    free = True
                    for r, s, e in active.values():
                        if r == room and start < e and s < end:
                            free = False
                            break
                    assert cal.is_free(room, start, end) is free
            elif op == 3 and history:
                seed = (seed * 1103515245 + 12345) % 2147483648
                tok = history[seed % len(history)]
                was_active = tok in active
                if was_active:
                    del active[tok]
                assert cal.cancel(tok) is was_active
            elif op == 4 and history:
                seed = (seed * 1103515245 + 12345) % 2147483648
                tok = history[seed % len(history)]
                if start >= end:
                    expect_value_error(cal.move, tok, start, end)
                elif tok not in active:
                    assert cal.move(tok, start, end) is False
                else:
                    tok_room = active[tok][0]
                    conflict = False
                    for k, (r, s, e) in active.items():
                        if k != tok and r == tok_room and start < e and s < end:
                            conflict = True
                            break
                    if conflict:
                        assert cal.move(tok, start, end) is False
                    else:
                        assert cal.move(tok, start, end) is True
                        active[tok] = (tok_room, start, end)
            else:
                for check_room in rooms:
                    expected = sort_by_start(
                        [(s, e, k) for k, (r, s, e) in active.items() if r == check_room]
                    )
                    assert cal.bookings(check_room) == expected

        for check_room in rooms:
            expected = sort_by_start(
                [(s, e, k) for k, (r, s, e) in active.items() if r == check_room]
            )
            assert cal.bookings(check_room) == expected
    except AssertionError:
        raise
    except Exception:
        assert False, "unexpected exception in test_deterministic_randomized_oracle"
