"""Behavioural test suite for the booking calendar contract."""


def expect_value_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    except Exception as exc:
        raise AssertionError("expected ValueError, got another exception") from exc
    raise AssertionError("expected ValueError, but call returned normally")


def sort_by_start(entries):
    out = []
    for item in entries:
        pos = len(out)
        while pos > 0 and out[pos - 1][0] > item[0]:
            pos -= 1
        out.insert(pos, item)
    return out


def pick_unissued_tokens(new_calendar, known):
    other_cal = new_calendar()
    pool = [
        other_cal.book("probe", idx * 2, idx * 2 + 1)
        for idx in range(len(known) + 4)
    ]
    result = []
    for tok in pool:
        if tok not in known:
            result.append(tok)
    for cand in (-1, 0, 999999, "unknown-booking-token", ("tuple-token", 1)):
        if cand not in known:
            result.append(cand)
    return result


def test_basic_book_and_opaque_ids(new_calendar):
    try:
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 9, 10) is True

        b1 = cal.book("atlas", 100, 200)
        assert b1 is not None
        seen = {b1: True}
        assert len(seen) == 1
        assert cal.bookings("atlas") == [(100, 200, b1)]
        assert cal.is_free("atlas", 100, 200) is False

        b2 = cal.book("atlas", 200, 300)
        assert b2 is not None
        assert b2 != b1
        seen[b2] = True
        assert len(seen) == 2

        b3 = cal.book("boreas", 100, 200)
        assert b3 is not None
        assert b3 not in seen
        seen[b3] = True
        assert len(seen) == 3

        assert cal.bookings("atlas") == [(100, 200, b1), (200, 300, b2)]
        assert cal.bookings("boreas") == [(100, 200, b3)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_adjacent_and_gap_bookings(new_calendar):
    try:
        cal = new_calendar()
        mid = cal.book("atlas", 10, 20)
        assert mid is not None

        right = cal.book("atlas", 20, 30)
        assert right is not None

        left = cal.book("atlas", 0, 10)
        assert left is not None

        far = cal.book("atlas", 40, 50)
        assert far is not None

        assert cal.is_free("atlas", 30, 40) is True
        gap = cal.book("atlas", 30, 40)
        assert gap is not None
        assert cal.is_free("atlas", 30, 40) is False

        assert cal.bookings("atlas") == [
            (0, 10, left),
            (10, 20, mid),
            (20, 30, right),
            (30, 40, gap),
            (40, 50, far),
        ]

        u2 = cal.book("unit", 5, 6)
        u1 = cal.book("unit", 4, 5)
        u3 = cal.book("unit", 6, 7)
        assert u1 is not None and u2 is not None and u3 is not None
        assert cal.bookings("unit") == [(4, 5, u1), (5, 6, u2), (6, 7, u3)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_book_overlap_geometries(new_calendar):
    try:
        cal = new_calendar()
        b1 = cal.book("atlas", 10, 20)
        assert b1 is not None

        overlapping = [
            (10, 20),
            (10, 11),
            (19, 20),
            (12, 18),
            (10, 15),
            (15, 20),
            (10, 25),
            (5, 20),
            (5, 11),
            (5, 15),
            (15, 25),
            (19, 25),
            (5, 25),
        ]
        for s, e in overlapping:
            assert cal.book("atlas", s, e) is None
            assert cal.bookings("atlas") == [(10, 20, b1)]

        b2 = cal.book("atlas", 30, 40)
        b3 = cal.book("atlas", 50, 60)
        assert b2 is not None and b3 is not None
        expected = [(10, 20, b1), (30, 40, b2), (50, 60, b3)]

        multi_overlaps = [
            (20, 50),
            (25, 45),
            (19, 31),
            (39, 51),
            (0, 100),
            (30, 40),
            (50, 60),
            (59, 70),
            (0, 11),
        ]
        for s, e in multi_overlaps:
            assert cal.book("atlas", s, e) is None
            assert cal.bookings("atlas") == expected
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_negative_zero_and_large_times(new_calendar):
    try:
        cal = new_calendar()
        b_pos_big = cal.book("r", 1000000, 1000050)
        b_fifty = cal.book("r", 50, 60)
        b_nine = cal.book("r", 9, 10)
        b_zero = cal.book("r", 0, 9)
        b_span = cal.book("r", -10, 0)
        b_neg = cal.book("r", -30, -10)
        b_neg_big = cal.book("r", -1000050, -1000000)

        for tok in (b_pos_big, b_fifty, b_nine, b_zero, b_span, b_neg, b_neg_big):
            assert tok is not None

        assert cal.book("r", -15, -5) is None
        assert cal.book("r", -1, 1) is None
        assert cal.book("r", 1000049, 1000060) is None
        assert cal.book("r", -1000060, -1000049) is None
        assert cal.is_free("r", -1000000, -30) is True
        assert cal.is_free("r", 10, 50) is True
        assert cal.is_free("r", -5, 5) is False

        assert cal.bookings("r") == [
            (-1000050, -1000000, b_neg_big),
            (-30, -10, b_neg),
            (-10, 0, b_span),
            (0, 9, b_zero),
            (9, 10, b_nine),
            (50, 60, b_fifty),
            (1000000, 1000050, b_pos_big),
        ]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_rooms_are_independent(new_calendar):
    try:
        cal = new_calendar()
        ba = cal.book("atlas", 10, 20)
        bb = cal.book("boreas", 10, 20)
        bc = cal.book("Atlas", 10, 20)
        bd = cal.book("", 10, 20)
        assert len({ba, bb, bc, bd}) == 4

        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("zephyr", 10, 20) is True
        assert cal.bookings("zephyr") == []

        bb2 = cal.book("boreas", 30, 40)
        assert bb2 is not None
        assert cal.move(ba, 30, 40) is True
        assert cal.bookings("atlas") == [(30, 40, ba)]
        assert cal.bookings("boreas") == [(10, 20, bb), (30, 40, bb2)]

        assert cal.cancel(ba) is True
        assert cal.bookings("atlas") == []
        assert cal.is_free("boreas", 10, 20) is False
        assert cal.is_free("boreas", 30, 40) is False
        assert cal.bookings("Atlas") == [(10, 20, bc)]
        assert cal.bookings("") == [(10, 20, bd)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_cancel_behaviour_and_id_non_reuse(new_calendar):
    try:
        cal = new_calendar()
        for bogus in pick_unissued_tokens(new_calendar, {}):
            assert cal.cancel(bogus) is False

        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 20, 30)
        assert b1 is not None and b2 is not None

        for bogus in pick_unissued_tokens(new_calendar, {b1: True, b2: True}):
            assert cal.cancel(bogus) is False
        assert cal.bookings("atlas") == [(10, 20, b1), (20, 30, b2)]

        assert cal.cancel(b1) is True
        assert cal.cancel(b1) is False
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.bookings("atlas") == [(20, 30, b2)]

        b3 = cal.book("atlas", 10, 20)
        assert b3 is not None
        assert b3 not in {b1, b2}

        assert cal.cancel(b1) is False
        assert cal.bookings("atlas") == [(10, 20, b3), (20, 30, b2)]
        assert cal.is_free("atlas", 10, 20) is False

        assert cal.cancel(b2) is True
        assert cal.cancel(b3) is True
        assert cal.bookings("atlas") == []

        b4 = cal.book("atlas", 10, 20)
        b5 = cal.book("boreas", 10, 20)
        assert b4 is not None and b5 is not None
        assert len({b1, b2, b3, b4, b5}) == 5
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_move_self_overlap_and_relocation(new_calendar):
    try:
        cal = new_calendar()
        b1 = cal.book("atlas", 10, 20)
        assert b1 is not None

        assert cal.move(b1, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, b1)]

        assert cal.move(b1, 15, 25) is True
        assert cal.is_free("atlas", 10, 15) is True
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.bookings("atlas") == [(15, 25, b1)]

        assert cal.move(b1, 10, 20) is True
        assert cal.is_free("atlas", 20, 25) is True
        assert cal.bookings("atlas") == [(10, 20, b1)]

        assert cal.move(b1, 12, 18) is True
        assert cal.is_free("atlas", 10, 12) is True
        assert cal.is_free("atlas", 18, 20) is True
        assert cal.bookings("atlas") == [(12, 18, b1)]

        assert cal.move(b1, 8, 22) is True
        assert cal.bookings("atlas") == [(8, 22, b1)]

        assert cal.move(b1, 40, 50) is True
        assert cal.is_free("atlas", 8, 22) is True
        b2 = cal.book("atlas", 8, 22)
        assert b2 is not None
        b3 = cal.book("atlas", 32, 40)
        assert b3 is not None

        assert cal.move(b1, 22, 32) is True
        assert cal.is_free("atlas", 40, 50) is True
        assert cal.bookings("atlas") == [
            (8, 22, b2),
            (22, 32, b1),
            (32, 40, b3),
        ]

        assert cal.cancel(b1) is True
        assert cal.is_free("atlas", 22, 32) is True
        assert cal.bookings("atlas") == [(8, 22, b2), (32, 40, b3)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_move_failures_preserve_state_and_reordering(new_calendar):
    try:
        cal = new_calendar()
        for bogus in pick_unissued_tokens(new_calendar, {}):
            assert cal.move(bogus, 10, 20) is False
        assert cal.bookings("atlas") == []

        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 30, 40)
        b3 = cal.book("atlas", 50, 60)

        for bogus in pick_unissued_tokens(new_calendar, {b1: True, b2: True, b3: True}):
            assert cal.move(bogus, 20, 25) is False
            assert cal.bookings("atlas") == [
                (10, 20, b1),
                (30, 40, b2),
                (50, 60, b3),
            ]

        for target_s, target_e in [
            (30, 40),
            (25, 31),
            (39, 45),
            (32, 38),
            (25, 45),
            (8, 31),
            (20, 55),
            (20, 60),
            (0, 51),
        ]:
            assert cal.move(b1, target_s, target_e) is False
            assert cal.bookings("atlas") == [
                (10, 20, b1),
                (30, 40, b2),
                (50, 60, b3),
            ]
            assert cal.is_free("atlas", 10, 20) is False

        assert cal.move(b1, 70, 80) is True
        assert cal.bookings("atlas") == [
            (30, 40, b2),
            (50, 60, b3),
            (70, 80, b1),
        ]

        assert cal.move(b3, 5, 15) is True
        assert cal.bookings("atlas") == [
            (5, 15, b3),
            (30, 40, b2),
            (70, 80, b1),
        ]

        assert cal.cancel(b2) is True
        assert cal.move(b2, 20, 25) is False
        assert cal.is_free("atlas", 20, 25) is True
        assert cal.bookings("atlas") == [(5, 15, b3), (70, 80, b1)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_is_free_queries_and_non_mutation(new_calendar):
    try:
        cal = new_calendar()
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.bookings("atlas") == []

        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 30, 40)
        assert b1 is not None and b2 is not None

        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("atlas", 40, 50) is True

        assert cal.is_free("atlas", 0, 11) is False
        assert cal.is_free("atlas", 19, 30) is False
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 12, 15) is False
        assert cal.is_free("atlas", 5, 25) is False
        assert cal.is_free("atlas", 20, 31) is False
        assert cal.is_free("atlas", 0, 50) is False

        b3 = cal.book("atlas", 50, 60)
        assert b3 is not None
        assert cal.is_free("atlas", 20, 50) is False
        assert cal.bookings("atlas") == [
            (10, 20, b1),
            (30, 40, b2),
            (50, 60, b3),
        ]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_bookings_returns_fresh_sorted_list(new_calendar):
    try:
        cal = new_calendar()
        empty_a = cal.bookings("atlas")
        empty_b = cal.bookings("atlas")
        assert empty_a == []
        assert empty_a is not empty_b
        empty_a.append((1, 2, "tamper"))
        assert cal.bookings("atlas") == []

        b3 = cal.book("atlas", 50, 60)
        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 30, 40)
        expected = [(10, 20, b1), (30, 40, b2), (50, 60, b3)]

        snap_a = cal.bookings("atlas")
        snap_b = cal.bookings("atlas")
        assert snap_a == expected
        assert snap_a is not snap_b

        snap_a.reverse()
        assert cal.bookings("atlas") == expected
        snap_a.clear()
        assert cal.bookings("atlas") == expected
        assert cal.is_free("atlas", 10, 20) is False
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_invalid_intervals_raise_value_error_first(new_calendar):
    try:
        cal = new_calendar()
        unissued_empty = pick_unissued_tokens(new_calendar, {})

        for s, e in [(5, 5), (0, 0), (-4, -4), (6, 5), (0, -1), (-2, -10)]:
            expect_value_error(cal.book, "atlas", s, e)
            expect_value_error(cal.is_free, "atlas", s, e)
            for bogus in unissued_empty:
                expect_value_error(cal.move, bogus, s, e)

        assert cal.bookings("atlas") == []

        b1 = cal.book("atlas", 10, 20)
        b2 = cal.book("atlas", 30, 40)
        assert b1 is not None and b2 is not None
        unissued_nonempty = pick_unissued_tokens(new_calendar, {b1: True, b2: True})

        for s, e in [(15, 15), (18, 12), (35, 35), (38, 32), (25, 25), (28, 22)]:
            expect_value_error(cal.book, "atlas", s, e)
            expect_value_error(cal.is_free, "atlas", s, e)
            expect_value_error(cal.move, b1, s, e)
            for bogus in unissued_nonempty:
                expect_value_error(cal.move, bogus, s, e)

        assert cal.bookings("atlas") == [(10, 20, b1), (30, 40, b2)]
        assert cal.is_free("atlas", 10, 20) is False

        assert cal.cancel(b2) is True
        for s, e in [(35, 35), (40, 30), (0, 0), (5, 2)]:
            expect_value_error(cal.move, b2, s, e)

        assert cal.bookings("atlas") == [(10, 20, b1)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_calendar_instances_are_isolated(new_calendar):
    try:
        cal_a = new_calendar()
        cal_b = new_calendar()

        ba = cal_a.book("atlas", 10, 20)
        assert ba is not None
        assert cal_b.is_free("atlas", 10, 20) is True
        assert cal_b.bookings("atlas") == []

        bb = cal_b.book("atlas", 10, 20)
        assert bb is not None
        assert cal_b.cancel(bb) is True
        assert cal_a.is_free("atlas", 10, 20) is False
        assert cal_a.bookings("atlas") == [(10, 20, ba)]
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def test_deterministic_state_machine_fuzz(new_calendar):
    try:
        rooms = ["alpha", "beta", "gamma"]
        seed = 1337
        for trial in range(15):
            cal = new_calendar()
            spare_cal = new_calendar()
            spare_tokens = [spare_cal.book("alpha", k * 2, k * 2 + 1) for k in range(100)]

            active = {}
            issued = []
            seen = {}

            for step in range(80):
                seed = (seed * 1103515245 + 12345) % 2147483648
                op = seed % 10
                seed = (seed * 1103515245 + 12345) % 2147483648
                rm = rooms[seed % len(rooms)]
                seed = (seed * 1103515245 + 12345) % 2147483648
                s = (seed % 41) - 15
                seed = (seed * 1103515245 + 12345) % 2147483648
                span = (seed % 15) - 2
                e = s + span

                unseen_tok = spare_tokens[0]
                for candidate in spare_tokens:
                    if candidate not in seen:
                        unseen_tok = candidate
                        break

                if op < 4:
                    if s >= e:
                        expect_value_error(cal.book, rm, s, e)
                    else:
                        conflict = False
                        for r0, s0, e0 in active.values():
                            if r0 == rm and s < e0 and s0 < e:
                                conflict = True
                        res = cal.book(rm, s, e)
                        if conflict:
                            assert res is None
                        else:
                            assert res is not None
                            assert res not in seen
                            seen[res] = True
                            issued.append(res)
                            active[res] = (rm, s, e)
                elif op < 7:
                    seed = (seed * 1103515245 + 12345) % 2147483648
                    if issued and (seed % 5 != 0):
                        tok = issued[seed % len(issued)]
                    else:
                        tok = unseen_tok
                    if s >= e:
                        expect_value_error(cal.move, tok, s, e)
                    elif tok not in active:
                        assert cal.move(tok, s, e) is False
                    else:
                        cur_room = active[tok][0]
                        conflict = False
                        for k0, (r0, s0, e0) in active.items():
                            if k0 != tok and r0 == cur_room and s < e0 and s0 < e:
                                conflict = True
                        res = cal.move(tok, s, e)
                        if conflict:
                            assert res is False
                        else:
                            assert res is True
                            active[tok] = (cur_room, s, e)
                elif op < 9:
                    seed = (seed * 1103515245 + 12345) % 2147483648
                    if issued and (seed % 4 != 0):
                        tok = issued[seed % len(issued)]
                    else:
                        tok = unseen_tok
                    if tok in active:
                        del active[tok]
                        assert cal.cancel(tok) is True
                    else:
                        assert cal.cancel(tok) is False
                else:
                    if s >= e:
                        expect_value_error(cal.is_free, rm, s, e)
                    else:
                        free = True
                        for r0, s0, e0 in active.values():
                            if r0 == rm and s < e0 and s0 < e:
                                free = False
                        assert cal.is_free(rm, s, e) is free

                for check_rm in rooms:
                    expected = sort_by_start(
                        [(s0, e0, k0) for k0, (r0, s0, e0) in active.items() if r0 == check_rm]
                    )
                    got = cal.bookings(check_rm)
                    assert got == expected
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc
