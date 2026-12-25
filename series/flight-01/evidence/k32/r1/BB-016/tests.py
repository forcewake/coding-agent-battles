"""Contract-level tests for the booking calendar."""


def overlaps(s1, e1, s2, e2):
    return s1 < e2 and s2 < e1


def expect_value_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    except BaseException:
        raise AssertionError("raised a non-ValueError exception")
    raise AssertionError("expected ValueError")


def book_ok(cal, room, start, end):
    ref = cal.book(room, start, end)
    assert ref is not None
    return ref


def draw(box, limit):
    box[0] = (box[0] * 1103515245 + 12345) % 2147483648
    return box[0] % limit


def test_book_and_bookings_basic_shape(new_calendar):
    try:
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        b1 = book_ok(cal, "atlas", 10, 20)
        b2 = book_ok(cal, "atlas", 30, 40)
        b3 = book_ok(cal, "boreal", 10, 20)
        assert b1 != b2
        assert b1 != b3
        assert b2 != b3
        assert cal.bookings("atlas") == [(10, 20, b1), (30, 40, b2)]
        assert cal.bookings("boreal") == [(10, 20, b3)]
        assert cal.bookings("unknown") == []
        assert cal.book("atlas", 10, 20) is None
        assert cal.book("atlas", 15, 25) is None
        assert cal.book("atlas", 5, 12) is None
        assert cal.bookings("atlas") == [(10, 20, b1), (30, 40, b2)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_half_open_overlap_edges(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 20)
        assert cal.is_free("r", 5, 10) is True
        assert cal.is_free("r", 20, 25) is True
        assert cal.is_free("r", 5, 11) is False
        assert cal.is_free("r", 19, 25) is False
        assert cal.is_free("r", 10, 20) is False
        assert cal.is_free("r", 10, 11) is False
        assert cal.is_free("r", 19, 20) is False

        bl = book_ok(cal, "r", 0, 10)
        br = book_ok(cal, "r", 20, 30)
        assert cal.bookings("r") == [(0, 10, bl), (10, 20, b1), (20, 30, br)]
        assert cal.is_free("r", -5, 0) is True
        assert cal.is_free("r", 30, 40) is True
        assert cal.is_free("r", -5, 1) is False
        assert cal.is_free("r", 29, 40) is False
        assert cal.is_free("r", 0, 30) is False
        assert cal.book("r", -5, 1) is None
        assert cal.book("r", 29, 40) is None
        assert cal.bookings("r") == [(0, 10, bl), (10, 20, b1), (20, 30, br)]

        b0 = book_ok(cal, "r", -5, 0)
        assert cal.bookings("r") == [
            (-5, 0, b0),
            (0, 10, bl),
            (10, 20, b1),
            (20, 30, br),
        ]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_containment_and_crossing_overlaps(new_calendar):
    try:
        cal = new_calendar()
        outer = book_ok(cal, "r", 100, 200)
        assert outer is not None
        assert cal.book("r", 120, 150) is None
        assert cal.book("r", 50, 300) is None
        assert cal.book("r", 100, 200) is None
        assert cal.book("r", 150, 250) is None
        assert cal.book("r", 50, 150) is None
        b_left = book_ok(cal, "r", 90, 100)
        b_right = book_ok(cal, "r", 200, 201)
        assert b_left != outer and b_right != outer and b_left != b_right
        assert cal.bookings("r") == [
            (90, 100, b_left),
            (100, 200, outer),
            (200, 201, b_right),
        ]

        cal2 = new_calendar()
        book_ok(cal2, "r", 120, 130)
        assert cal2.is_free("r", 100, 200) is False
        assert cal2.is_free("r", 110, 140) is False
        assert cal2.is_free("r", 100, 119) is True
        assert cal2.is_free("r", 131, 140) is True
        assert cal2.is_free("r", 130, 140) is True
        assert cal2.is_free("r", 100, 120) is True
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_rooms_do_not_interfere(new_calendar):
    try:
        cal = new_calendar()
        a1 = book_ok(cal, "A", 10, 20)
        b1 = book_ok(cal, "B", 10, 20)
        assert a1 != b1
        assert cal.is_free("A", 10, 20) is False
        assert cal.is_free("B", 10, 20) is False
        assert cal.is_free("C", 10, 20) is True
        assert cal.book("A", 10, 20) is None
        c1 = book_ok(cal, "C", 10, 20)

        assert cal.cancel(a1) is True
        assert cal.bookings("A") == []
        assert cal.bookings("B") == [(10, 20, b1)]
        assert cal.is_free("B", 10, 20) is False

        a2 = book_ok(cal, "A", 100, 110)
        b2 = book_ok(cal, "B", 40, 50)
        assert cal.move(b2, 105, 115) is True
        assert cal.bookings("A") == [(100, 110, a2)]
        assert cal.bookings("B") == [(10, 20, b1), (105, 115, b2)]
        assert cal.is_free("B", 40, 50) is True
        assert cal.is_free("A", 105, 109) is False
        assert cal.book("B", 107, 108) is None
        c2 = book_ok(cal, "C", 107, 108)
        assert c2 != c1
        assert cal.bookings("C") == [(10, 20, c1), (107, 108, c2)]
        assert cal.cancel(b2) is True
        assert cal.bookings("B") == [(10, 20, b1)]
        assert cal.bookings("A") == [(100, 110, a2)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_cancel_returns_and_frees_capacity(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 20)
        b2 = book_ok(cal, "r", 30, 40)
        assert cal.cancel(b1) is True
        assert cal.cancel(b1) is False
        assert cal.is_free("r", 10, 20) is True
        assert cal.bookings("r") == [(30, 40, b2)]
        assert cal.cancel(("missing", "token", -99)) is False
        assert cal.cancel("no-such-booking-ref-4242") is False

        b3 = book_ok(cal, "r", 10, 20)
        assert b3 != b1
        assert b3 != b2
        assert cal.bookings("r") == [(10, 20, b3), (30, 40, b2)]
        assert cal.move(b3, 30, 40) is False
        assert cal.move(b3, 35, 36) is False
        assert cal.bookings("r") == [(10, 20, b3), (30, 40, b2)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_ids_are_opaque_and_never_reused(new_calendar):
    try:
        cal = new_calendar()
        ever = []
        for i in range(12):
            room = "r" + str(i % 3)
            start = (i // 3) * 20
            ref = book_ok(cal, room, start, start + 10)
            assert ref not in ever
            ever.append(ref)

        for ref in ever[::2]:
            assert cal.cancel(ref) is True
        count_active = sum(1 for room in ("r0", "r1", "r2") for _ in cal.bookings(room))
        assert count_active == 6

        fresh = []
        for i in range(12):
            ref = book_ok(cal, "extra" + str(i), -50 + i * 2, -49 + i * 2)
            assert ref not in ever
            assert ref not in fresh
            fresh.append(ref)

        combined = ever + fresh
        assert len(set(combined)) == len(combined)

        cal2 = new_calendar()
        c1 = book_ok(cal2, "x", 0, 10)
        c2 = book_ok(cal2, "x", 20, 30)
        assert cal2.cancel(c1) is True
        c3 = book_ok(cal2, "x", 5, 8)
        assert c3 != c1 and c3 != c2
        assert cal2.cancel(c1) is False
        assert cal2.move(c1, 40, 50) is False
        assert cal2.bookings("x") == [(5, 8, c3), (20, 30, c2)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_bookings_order_is_by_start(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 50, 60)
        b2 = book_ok(cal, "r", -10, -5)
        b3 = book_ok(cal, "r", 10, 15)
        b4 = book_ok(cal, "other", 10, 15)
        b5 = book_ok(cal, "r", 0, 5)
        b6 = book_ok(cal, "r", -30, -20)
        assert cal.bookings("r") == [
            (-30, -20, b6),
            (-10, -5, b2),
            (0, 5, b5),
            (10, 15, b3),
            (50, 60, b1),
        ]
        assert cal.cancel(b3) is True
        assert cal.bookings("r") == [
            (-30, -20, b6),
            (-10, -5, b2),
            (0, 5, b5),
            (50, 60, b1),
        ]
        assert cal.bookings("other") == [(10, 15, b4)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_move_success_and_self_overlap(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 15)
        b2 = book_ok(cal, "r", 20, 25)
        b3 = book_ok(cal, "r", 30, 35)

        assert cal.move(b1, 40, 50) is True
        assert cal.bookings("r") == [(20, 25, b2), (30, 35, b3), (40, 50, b1)]
        assert cal.is_free("r", 10, 15) is True
        b4 = book_ok(cal, "r", 10, 15)
        assert b4 != b1

        assert cal.move(b3, 30, 35) is True
        assert cal.move(b3, 31, 34) is True
        assert cal.move(b3, 28, 34) is True
        assert cal.move(b3, 15, 20) is True
        assert cal.bookings("r") == [
            (10, 15, b4),
            (15, 20, b3),
            (20, 25, b2),
            (40, 50, b1),
        ]
        assert cal.is_free("r", 28, 35) is True
        assert cal.cancel(b3) is True
        assert cal.bookings("r") == [(10, 15, b4), (20, 25, b2), (40, 50, b1)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_move_failures_are_atomic(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 20)
        b2 = book_ok(cal, "r", 30, 40)
        ob = book_ok(cal, "other", 12, 18)
        before = cal.bookings("r")

        assert cal.move(b1, 25, 35) is False
        assert cal.move(b1, 30, 35) is False
        assert cal.move(b1, 15, 31) is False
        assert cal.move(b1, 5, 35) is False
        assert cal.bookings("r") == before
        assert cal.is_free("r", 10, 20) is False
        assert cal.is_free("r", 25, 30) is True
        assert cal.is_free("other", 12, 18) is False
        assert cal.bookings("other") == [(12, 18, ob)]

        missing = ("never", "issued", 1)
        assert cal.move(missing, 60, 70) is False
        assert cal.move("missing-ref-xyz", 60, 70) is False
        assert cal.is_free("r", 60, 70) is True
        assert cal.bookings("r") == before

        b3 = book_ok(cal, "r", 50, 60)
        assert cal.cancel(b3) is True
        assert cal.move(b3, 50, 60) is False
        assert cal.move(b3, 70, 80) is False
        assert cal.bookings("r") == before
        assert cal.is_free("r", 50, 60) is True
        assert cal.is_free("r", 70, 80) is True

        b4 = book_ok(cal, "r", 50, 60)
        assert b4 != b3
        assert cal.move(b3, 52, 55) is False
        assert cal.move(b3, 0, 5) is False
        assert cal.bookings("r") == [(10, 20, b1), (30, 40, b2), (50, 60, b4)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_value_error_before_anything_else(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 20)
        b2 = book_ok(cal, "r", 30, 40)
        gone = book_ok(cal, "r", 50, 60)
        assert cal.cancel(gone) is True

        bad_pairs = [(10, 10), (0, 0), (-5, -5), (20, 10), (35, 32), (12, 12), (60, 10)]
        for s, e in bad_pairs:
            expect_value_error(cal.book, "r", s, e)
            expect_value_error(cal.book, "fresh-room", s, e)
            expect_value_error(cal.is_free, "r", s, e)
            expect_value_error(cal.is_free, "fresh-room", s, e)
            expect_value_error(cal.move, b1, s, e)
            expect_value_error(cal.move, b2, s, e)
            expect_value_error(cal.move, gone, s, e)
            expect_value_error(cal.move, ("absent", s, e), s, e)

        assert cal.bookings("r") == [(10, 20, b1), (30, 40, b2)]
        assert cal.bookings("fresh-room") == []
        assert cal.is_free("r", 50, 60) is True
        assert cal.move(gone, 60, 70) is False
        assert cal.cancel(b2) is True
        assert cal.move(b1, 15, 25) is True
        assert cal.bookings("r") == [(15, 25, b1)]
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_bookings_returns_new_list(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", 10, 20)
        b2 = book_ok(cal, "r", 30, 40)
        first = cal.bookings("r")
        assert first == [(10, 20, b1), (30, 40, b2)]
        first.pop(0)
        first.append((99, 100, "injected"))
        second = cal.bookings("r")
        assert second == [(10, 20, b1), (30, 40, b2)]
        assert cal.bookings("empty") == []
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_negative_and_large_times(new_calendar):
    try:
        cal = new_calendar()
        b1 = book_ok(cal, "r", -100, -50)
        b2 = book_ok(cal, "r", -50, 0)
        assert cal.book("r", -60, -40) is None
        assert cal.is_free("r", -101, -100) is True
        assert cal.is_free("r", -50, -49) is False
        big = 10 ** 15
        b3 = book_ok(cal, "r", big, big + 100)
        assert cal.book("r", big - 1, big + 1) is None
        assert cal.book("r", big + 100, big + 200) is not None
        assert cal.move(b1, -200, -100) is True
        assert cal.move(b2, -50, 10) is True
        assert cal.bookings("r")[0] == (-200, -100, b1)
        assert cal.bookings("r")[1] == (-50, 10, b2)
        assert cal.bookings("r")[2] == (big, big + 100, b3)
        expect_value_error(cal.book, "r", -7, -7)
        expect_value_error(cal.is_free, "r", -7, -8)
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")


def test_model_based_mixed_operations(new_calendar):
    try:
        cal = new_calendar()
        rooms = ["alpha", "beta", "gamma"]
        box = [987654321]
        model = {}
        history = []
        ever = set()

        for step in range(260):
            kind = draw(box, 6)
            room = rooms[draw(box, 3)]
            s = draw(box, 90) - 45
            e = s + draw(box, 9)

            if kind in (0, 4):
                if s >= e:
                    expect_value_error(cal.book, room, s, e)
                else:
                    conflict = any(
                        overlaps(s, e, st, en)
                        for ref, (rm, st, en) in model.items()
                        if rm == room
                    )
                    ref = cal.book(room, s, e)
                    if conflict:
                        assert ref is None
                    else:
                        assert ref is not None
                        assert ref not in ever
                        ever.add(ref)
                        model[ref] = (room, s, e)
                        history.append(ref)

            elif kind == 1:
                if history and draw(box, 4) != 0:
                    target = history[draw(box, len(history))]
                else:
                    target = ("ghost-ref", step)
                present = target in model
                res = cal.cancel(target)
                assert res is present
                if present:
                    del model[target]

            elif kind == 2:
                if history and draw(box, 5) != 0:
                    target = history[draw(box, len(history))]
                else:
                    target = ("absent-ref", step)
                if s >= e:
                    expect_value_error(cal.move, target, s, e)
                else:
                    present = target in model
                    if present:
                        rm = model[target][0]
                        conflict = any(
                            k != target and overlaps(s, e, st, en)
                            for k, (r, st, en) in model.items()
                            if r == rm
                        )
                    else:
                        rm = room
                        conflict = False
                    expected = present and not conflict
                    res = cal.move(target, s, e)
                    assert res is expected
                    if expected:
                        model[target] = (rm, s, e)

            else:
                ps = draw(box, 90) - 45
                pe = ps + draw(box, 12) + 1
                expected_free = not any(
                    overlaps(ps, pe, st, en)
                    for ref, (rm, st, en) in model.items()
                    if rm == room
                )
                assert cal.is_free(room, ps, pe) is expected_free

            for rm in rooms:
                expected_list = sorted(
                    (st, en, ref)
                    for ref, (r, st, en) in model.items()
                    if r == rm
                )
                assert cal.bookings(rm) == expected_list

            for probe_s in (-30, -5, 10, 25):
                probe_e = probe_s + 5
                want = not any(
                    overlaps(probe_s, probe_e, st, en)
                    for ref, (rm, st, en) in model.items()
                    if rm == room
                )
                assert cal.is_free(room, probe_s, probe_e) is want
    except AssertionError:
        raise
    except BaseException:
        raise AssertionError("unexpected exception")
