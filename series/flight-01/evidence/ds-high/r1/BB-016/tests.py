"""Contract tests for the room booking calendar."""


def expect_value_error(action):
    try:
        action()
    except ValueError:
        return
    except Exception:
        assert False
    assert False


def test_basic_booking_and_lookup(new_calendar):
    try:
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 9, 10) is True

        booking = cal.book("atlas", 9, 10)
        assert booking is not None
        assert cal.bookings("atlas") == [(9, 10, booking)]
        assert cal.is_free("atlas", 9, 10) is False
    except Exception:
        assert False


def test_book_allows_back_to_back_intervals(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        after = cal.book("atlas", 20, 30)
        assert after is not None
        before = cal.book("atlas", 5, 10)
        assert before is not None
        assert cal.bookings("atlas") == [
            (5, 10, before),
            (10, 20, first),
            (20, 30, after),
        ]
    except Exception:
        assert False


def test_book_rejects_every_overlap_shape_without_changing_state(new_calendar):
    try:
        cal = new_calendar()
        original = cal.book("atlas", 10, 20)
        assert original is not None
        conflicts = [
            (10, 20),
            (12, 18),
            (5, 25),
            (5, 15),
            (15, 25),
            (10, 15),
            (15, 20),
            (11, 12),
        ]
        for start, end in conflicts:
            assert cal.book("atlas", start, end) is None
            assert cal.bookings("atlas") == [(10, 20, original)]
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
    except Exception:
        assert False


def test_book_checks_every_existing_booking_for_overlap(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("atlas", 30, 40)
        c = cal.book("atlas", 50, 60)
        assert a is not None and b is not None and c is not None
        assert cal.book("atlas", 5, 15) is None
        assert cal.book("atlas", 22, 35) is None
        assert cal.book("atlas", 45, 55) is None
        assert cal.book("atlas", 12, 55) is None
        assert cal.bookings("atlas") == [
            (10, 20, a),
            (30, 40, b),
            (50, 60, c),
        ]
    except Exception:
        assert False


def test_rooms_are_independent(new_calendar):
    try:
        cal = new_calendar()
        atlas = cal.book("atlas", 10, 20)
        borealis = cal.book("borealis", 10, 20)
        gamma = cal.book("gamma", 30, 40)
        assert atlas is not None and borealis is not None and gamma is not None
        assert cal.bookings("atlas") == [(10, 20, atlas)]
        assert cal.bookings("borealis") == [(10, 20, borealis)]
        assert cal.bookings("gamma") == [(30, 40, gamma)]
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.book("atlas", 15, 25) is None
        assert cal.is_free("delta", 15, 25) is True
        assert cal.book("delta", 15, 25) is not None
    except Exception:
        assert False


def test_cancel_active_booking_and_repeat_cancel(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("atlas", 20, 30)
        other = cal.book("borealis", 10, 20)
        assert a is not None and b is not None and other is not None

        assert cal.cancel(a) is True
        assert cal.cancel(a) is False
        assert cal.bookings("atlas") == [(20, 30, b)]
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.bookings("borealis") == [(10, 20, other)]
        assert cal.is_free("borealis", 10, 20) is False

        replacement = cal.book("atlas", 10, 20)
        assert replacement is not None
        assert replacement != a
        assert cal.bookings("atlas") == [(10, 20, replacement), (20, 30, b)]
    except Exception:
        assert False


def test_cancel_unknown_id_is_false_and_keeps_state(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 0, 5)
        b = cal.book("atlas", 5, 10)
        assert a is not None and b is not None
        unknown = object()
        assert cal.cancel(unknown) is False
        assert cal.bookings("atlas") == [(0, 5, a), (5, 10, b)]
        assert cal.cancel(b) is True
        assert cal.cancel(b) is False
        assert cal.bookings("atlas") == [(0, 5, a)]
        assert cal.is_free("atlas", 5, 10) is True
        assert cal.is_free("atlas", 0, 10) is False
        c = cal.book("atlas", 5, 10)
        assert c is not None
        assert cal.bookings("atlas") == [(0, 5, a), (5, 10, c)]
    except Exception:
        assert False


def test_move_updates_booking_and_frees_old_interval(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("atlas", 30, 40)
        assert a is not None and b is not None

        assert cal.move(a, 15, 25) is True
        assert cal.bookings("atlas") == [(15, 25, a), (30, 40, b)]
        assert cal.is_free("atlas", 10, 15) is True
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.is_free("atlas", 20, 25) is False
        assert cal.is_free("atlas", 25, 30) is True
        assert cal.cancel(a) is True
        assert cal.bookings("atlas") == [(30, 40, b)]
    except Exception:
        assert False


def test_move_may_overlap_its_own_old_interval(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        assert a is not None
        assert cal.move(a, 5, 15) is True
        assert cal.bookings("atlas") == [(5, 15, a)]
        assert cal.move(a, 5, 15) is True
        assert cal.bookings("atlas") == [(5, 15, a)]
        assert cal.move(a, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, a)]
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 5, 10) is True
    except Exception:
        assert False


def test_move_allows_touching_boundaries(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 0, 10)
        b = cal.book("atlas", 20, 30)
        assert a is not None and b is not None
        assert cal.move(a, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, a), (20, 30, b)]
        assert cal.move(a, 30, 40) is True
        assert cal.bookings("atlas") == [(20, 30, b), (30, 40, a)]
    except Exception:
        assert False


def test_move_conflict_fails_without_mutating_either_booking(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("atlas", 30, 40)
        assert a is not None and b is not None

        assert cal.move(a, 25, 35) is False
        assert cal.bookings("atlas") == [(10, 20, a), (30, 40, b)]
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 30, 40) is False

        assert cal.move(a, 35, 45) is False
        assert cal.bookings("atlas") == [(10, 20, a), (30, 40, b)]

        assert cal.move(a, 20, 30) is True
        assert cal.bookings("atlas") == [(20, 30, a), (30, 40, b)]
    except Exception:
        assert False


def test_move_respects_rooms(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("borealis", 5, 15)
        assert a is not None and b is not None
        assert cal.move(a, 5, 15) is True
        assert cal.bookings("atlas") == [(5, 15, a)]
        assert cal.bookings("borealis") == [(5, 15, b)]
        assert cal.is_free("atlas", 15, 20) is True
        assert cal.is_free("borealis", 5, 15) is False
    except Exception:
        assert False


def test_move_inactive_or_unknown_booking_returns_false(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        assert a is not None
        assert cal.cancel(a) is True
        assert cal.move(a, 12, 18) is False
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 10, 20) is True

        unknown = object()
        assert cal.move(unknown, 0, 5) is False
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 0, 5) is True
    except Exception:
        assert False


def test_bookings_are_sorted_and_are_new_lists(new_calendar):
    try:
        cal = new_calendar()
        late = cal.book("atlas", 10, 20)
        early = cal.book("atlas", 0, 5)
        middle = cal.book("atlas", 5, 10)
        negative = cal.book("atlas", -10, -5)
        other = cal.book("borealis", -1, 1)
        assert late is not None and early is not None
        assert middle is not None and negative is not None and other is not None

        expected = [(-10, -5, negative), (0, 5, early), (5, 10, middle), (10, 20, late)]
        assert cal.bookings("atlas") == expected
        assert cal.bookings("borealis") == [(-1, 1, other)]

        snapshot = cal.bookings("atlas")
        snapshot.clear()
        assert cal.bookings("atlas") == expected
        snapshot_again = cal.bookings("atlas")
        snapshot_again.append((100, 200, object()))
        assert cal.bookings("atlas") == expected
    except Exception:
        assert False


def test_cancelled_bookings_are_not_listed(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 1, 2)
        b = cal.book("atlas", 2, 3)
        c = cal.book("atlas", 3, 4)
        d = cal.book("borealis", 1, 2)
        assert a is not None and b is not None and c is not None and d is not None
        assert cal.cancel(b) is True
        assert cal.cancel(c) is True
        assert cal.bookings("atlas") == [(1, 2, a)]
        assert cal.bookings("borealis") == [(1, 2, d)]
        assert cal.cancel(a) is True
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 1, 4) is True
    except Exception:
        assert False


def test_negative_and_large_times_work(new_calendar):
    try:
        cal = new_calendar()
        huge = 10 ** 12
        a = cal.book("atlas", -100, -50)
        b = cal.book("atlas", -50, 0)
        c = cal.book("atlas", huge, huge + 5)
        assert a is not None and b is not None and c is not None
        assert cal.bookings("atlas") == [
            (-100, -50, a),
            (-50, 0, b),
            (huge, huge + 5, c),
        ]
        assert cal.is_free("atlas", -75, -60) is False
        assert cal.is_free("atlas", -150, -100) is True
        assert cal.is_free("atlas", huge, huge + 5) is False
        assert cal.is_free("atlas", huge + 5, huge + 10) is True
    except Exception:
        assert False


def test_is_free_checks_all_overlap_shapes_and_touching(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        assert a is not None
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 12, 18) is False
        assert cal.is_free("atlas", 5, 25) is False
        assert cal.is_free("atlas", 5, 15) is False
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.is_free("atlas", 10, 15) is False
        assert cal.is_free("atlas", 15, 20) is False
        assert cal.is_free("borealis", 10, 20) is True
    except Exception:
        assert False


def test_invalid_intervals_for_book_raise_and_change_nothing(new_calendar):
    try:
        cal = new_calendar()
        expect_value_error(lambda: cal.book("atlas", 5, 5))
        expect_value_error(lambda: cal.book("atlas", 6, 5))
        expect_value_error(lambda: cal.book("atlas", 0, -1))
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 0, 100) is True

        a = cal.book("atlas", 10, 20)
        assert a is not None
        before = cal.bookings("atlas")
        expect_value_error(lambda: cal.book("atlas", 15, 15))
        expect_value_error(lambda: cal.book("atlas", 25, 20))
        expect_value_error(lambda: cal.book("atlas", 25, 5))
        assert cal.bookings("atlas") == before
        assert cal.is_free("atlas", 10, 20) is False

        expect_value_error(lambda: cal.book("atlas", 30, 30))
        assert cal.bookings("atlas") == before
        c = cal.book("atlas", 20, 30)
        assert c is not None
        assert cal.bookings("atlas") == [(10, 20, a), (20, 30, c)]
    except Exception:
        assert False


def test_invalid_intervals_for_is_free_raise(new_calendar):
    try:
        cal = new_calendar()
        expect_value_error(lambda: cal.is_free("atlas", 5, 5))
        expect_value_error(lambda: cal.is_free("atlas", 7, 3))
        expect_value_error(lambda: cal.is_free("empty", 2, 2))
        a = cal.book("atlas", 10, 20)
        assert a is not None
        before = cal.bookings("atlas")
        expect_value_error(lambda: cal.is_free("atlas", 15, 15))
        expect_value_error(lambda: cal.is_free("atlas", 30, 10))
        expect_value_error(lambda: cal.is_free("atlas", 0, -1))
        assert cal.bookings("atlas") == before
        assert cal.is_free("atlas", 10, 20) is False
    except Exception:
        assert False


def test_invalid_intervals_for_move_raise_before_anything_else(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("atlas", 10, 20)
        b = cal.book("atlas", 30, 40)
        assert a is not None and b is not None
        before = cal.bookings("atlas")
        expect_value_error(lambda: cal.move(a, 10, 10))
        expect_value_error(lambda: cal.move(a, 25, 20))
        expect_value_error(lambda: cal.move(a, 35, 35))
        expect_value_error(lambda: cal.move(a, 35, 25))
        assert cal.bookings("atlas") == before
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 20, 30) is True

        assert cal.cancel(a) is True
        expect_value_error(lambda: cal.move(a, 10, 10))
        expect_value_error(lambda: cal.move(a, 20, 15))
        unknown = object()
        expect_value_error(lambda: cal.move(unknown, 10, 10))
        expect_value_error(lambda: cal.move(unknown, 35, 35))
        assert cal.bookings("atlas") == [(30, 40, b)]
        assert cal.is_free("atlas", 10, 20) is True
    except Exception:
        assert False


def test_booking_ids_are_unique_for_life_of_calendar(new_calendar):
    try:
        cal = new_calendar()
        seen = set()

        first = cal.book("atlas", 0, 1)
        assert first is not None
        seen.add(first)
        assert len(seen) == 1
        assert cal.cancel(first) is True

        second = cal.book("atlas", 0, 1)
        assert second is not None
        seen.add(second)
        assert len(seen) == 2

        third = cal.book("atlas", 1, 2)
        fourth = cal.book("borealis", 0, 1)
        assert third is not None and fourth is not None
        seen.add(third)
        seen.add(fourth)
        assert len(seen) == 4

        assert cal.cancel(second) is True
        assert cal.cancel(third) is True
        assert cal.cancel(fourth) is True
        for index in range(10):
            fresh = cal.book("atlas", index * 2, index * 2 + 1)
            assert fresh is not None
            seen.add(fresh)
            assert len(seen) == 4 + index + 1
    except Exception:
        assert False
