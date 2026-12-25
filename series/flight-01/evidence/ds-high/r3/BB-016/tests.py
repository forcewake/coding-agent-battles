"""Behavioural tests for the booking calendar contract."""


def assert_value_error(action):
    try:
        action()
    except ValueError:
        return
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


def test_empty_calendar_and_unknown_keys(new_calendar):
    try:
        cal = new_calendar()
        unknown = object()
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.cancel(unknown) is False
        assert cal.move(unknown, 0, 10) is False
        assert cal.bookings("atlas") == []
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_book_returns_distinct_usable_keys(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 0, 10)
        second = cal.book("atlas", 10, 20)
        third = cal.book("boreal", 0, 10)
        assert first is not None
        assert second is not None
        assert third is not None
        assert first != second
        assert first != third
        assert second != third
        assert len({first, second, third}) == 3
        assert cal.cancel(first) is True
        replacement = cal.book("atlas", 0, 10)
        assert replacement is not None
        assert replacement != first
        assert replacement != second
        assert replacement != third
        assert cal.bookings("atlas") == [(0, 10, replacement), (10, 20, second)]
        assert cal.cancel(replacement) is True
        assert cal.bookings("atlas") == [(10, 20, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_back_to_back_and_overlapping_intervals(new_calendar):
    try:
        cal = new_calendar()
        middle = cal.book("atlas", 10, 20)
        before = cal.book("atlas", 0, 10)
        after = cal.book("atlas", 20, 30)
        assert middle is not None
        assert before is not None
        assert after is not None
        assert cal.book("atlas", 12, 18) is None
        assert cal.book("atlas", 5, 15) is None
        assert cal.book("atlas", 15, 25) is None
        assert cal.book("atlas", 8, 22) is None
        assert cal.book("atlas", 10, 20) is None
        assert cal.book("atlas", 0, 30) is None
        assert cal.is_free("atlas", 9, 10) is False
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 20, 21) is False
        assert cal.is_free("atlas", 15, 20) is False
        assert cal.is_free("atlas", 30, 31) is True
        assert cal.is_free("atlas", 0, 1) is False
        assert cal.bookings("atlas") == [
            (0, 10, before),
            (10, 20, middle),
            (20, 30, after),
        ]
        solo = cal.book("boreal", 10, 20)
        assert solo is not None
        assert cal.is_free("boreal", 9, 10) is True
        assert cal.is_free("boreal", 20, 21) is True
        assert cal.is_free("boreal", 5, 10) is True
        assert cal.is_free("boreal", 5, 15) is False
        assert cal.is_free("boreal", 10, 20) is False
        assert cal.book("boreal", 10, 20) is None
        assert cal.book("boreal", 20, 21) is not None
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_rooms_are_independent_strings(new_calendar):
    try:
        cal = new_calendar()
        lower = cal.book("atlas", 10, 20)
        upper = cal.book("Atlas", 10, 20)
        other = cal.book("boreal", 10, 20)
        assert lower is not None
        assert upper is not None
        assert other is not None
        assert cal.bookings("atlas") == [(10, 20, lower)]
        assert cal.bookings("Atlas") == [(10, 20, upper)]
        assert cal.bookings("boreal") == [(10, 20, other)]
        assert cal.bookings("empty") == []
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("other", 10, 20) is True
        assert cal.cancel(lower) is True
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("Atlas", 10, 20) is False
        assert cal.bookings("Atlas") == [(10, 20, upper)]
        assert cal.bookings("boreal") == [(10, 20, other)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_bookings_order_and_fresh_list(new_calendar):
    try:
        cal = new_calendar()
        late = cal.book("atlas", 30, 40)
        early = cal.book("atlas", 5, 8)
        middle = cal.book("atlas", 12, 13)
        assert late is not None
        assert early is not None
        assert middle is not None
        listing = cal.bookings("atlas")
        expected = [(5, 8, early), (12, 13, middle), (30, 40, late)]
        assert listing == expected
        assert listing is not cal.bookings("atlas")
        listing.clear()
        assert cal.bookings("atlas") == expected
        second_listing = cal.bookings("atlas")
        second_listing.append((100, 101, object()))
        assert cal.bookings("atlas") == expected
        assert cal.bookings("boreal") == []
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_cancel_semantics(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 0, 10)
        second = cal.book("atlas", 20, 30)
        outside = cal.book("boreal", 20, 30)
        assert first is not None
        assert second is not None
        assert outside is not None
        assert cal.cancel(first) is True
        assert cal.cancel(first) is False
        assert cal.cancel(second) is True
        assert cal.cancel(second) is False
        assert cal.cancel(object()) is False
        assert cal.bookings("atlas") == []
        assert cal.bookings("boreal") == [(20, 30, outside)]
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("boreal", 20, 30) is False
        again = cal.book("atlas", 0, 10)
        assert again is not None
        assert again != first
        assert cal.cancel(again) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_move_changes_interval_and_keeps_booking(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        elsewhere = cal.book("boreal", 10, 20)
        assert first is not None
        assert second is not None
        assert elsewhere is not None
        assert cal.move(first, 40, 50) is True
        assert cal.bookings("atlas") == [(30, 40, second), (40, 50, first)]
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("atlas", 25, 30) is True
        assert cal.is_free("atlas", 40, 50) is False
        assert cal.is_free("atlas", 35, 45) is False
        assert cal.bookings("boreal") == [(10, 20, elsewhere)]
        assert cal.move(second, 0, 10) is True
        assert cal.bookings("atlas") == [(0, 10, second), (40, 50, first)]
        assert cal.is_free("atlas", 30, 40) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_move_may_overlap_itself(new_calendar):
    try:
        cal = new_calendar()
        booking = cal.book("atlas", 10, 20)
        assert booking is not None
        assert cal.move(booking, 12, 18) is True
        assert cal.bookings("atlas") == [(12, 18, booking)]
        assert cal.is_free("atlas", 10, 12) is True
        assert cal.is_free("atlas", 18, 20) is True
        assert cal.is_free("atlas", 12, 18) is False
        assert cal.move(booking, 12, 18) is True
        assert cal.bookings("atlas") == [(12, 18, booking)]
        assert cal.move(booking, 0, 25) is True
        assert cal.bookings("atlas") == [(0, 25, booking)]
        assert cal.move(booking, 5, 15) is True
        assert cal.bookings("atlas") == [(5, 15, booking)]
        assert cal.is_free("atlas", 0, 5) is True
        assert cal.is_free("atlas", 15, 25) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_move_conflict_fails_without_changes(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 25, 35)
        assert first is not None
        assert second is not None
        assert cal.move(first, 15, 30) is False
        assert cal.bookings("atlas") == [(10, 20, first), (25, 35, second)]
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 20, 25) is True
        assert cal.move(first, 20, 25) is True
        assert cal.bookings("atlas") == [(20, 25, first), (25, 35, second)]
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.move(second, 20, 25) is False
        assert cal.bookings("atlas") == [(20, 25, first), (25, 35, second)]
        assert cal.move(second, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, second), (20, 25, first)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_move_inactive_or_cancelled_fails(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.cancel(first) is True
        assert cal.move(first, 50, 60) is False
        assert cal.bookings("atlas") == [(30, 40, second)]
        assert cal.move(object(), 50, 60) is False
        assert cal.bookings("atlas") == [(30, 40, second)]
        assert cal.cancel(second) is True
        assert cal.move(second, 50, 60) is False
        assert cal.bookings("atlas") == []
        assert cal.move(object(), 50, 60) is False
        assert cal.is_free("atlas", 50, 60) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_invalid_intervals_raise_before_anything_else(new_calendar):
    try:
        cal = new_calendar()
        existing = cal.book("atlas", 10, 20)
        assert existing is not None
        assert_value_error(lambda: cal.book("atlas", 15, 15))
        assert_value_error(lambda: cal.book("atlas", 15, 12))
        assert_value_error(lambda: cal.book("empty", 5, 5))
        assert_value_error(lambda: cal.book("empty", 5, 4))
        assert_value_error(lambda: cal.move(existing, 15, 15))
        assert_value_error(lambda: cal.move(existing, 15, 12))
        assert_value_error(lambda: cal.move(object(), 15, 15))
        assert_value_error(lambda: cal.move(object(), 15, 12))
        assert_value_error(lambda: cal.is_free("atlas", 15, 15))
        assert_value_error(lambda: cal.is_free("atlas", 15, 12))
        assert_value_error(lambda: cal.is_free("empty", 5, 5))
        cancelled = cal.book("atlas", 30, 40)
        assert cancelled is not None
        assert cal.cancel(cancelled) is True
        assert_value_error(lambda: cal.move(cancelled, 40, 40))
        assert_value_error(lambda: cal.move(cancelled, 40, 30))
        assert cal.bookings("atlas") == [(10, 20, existing)]
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("atlas", 30, 40) is True
        usable = cal.book("atlas", 20, 30)
        assert usable is not None
        assert cal.bookings("atlas") == [(10, 20, existing), (20, 30, usable)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")


def test_large_integer_times(new_calendar):
    try:
        cal = new_calendar()
        base = 10 ** 18
        first = cal.book("atlas", base, base + 2)
        second = cal.book("atlas", base + 2, base + 3)
        assert first is not None
        assert second is not None
        assert cal.book("atlas", base + 1, base + 2) is None
        assert cal.is_free("atlas", base, base + 1) is False
        assert cal.is_free("atlas", base + 3, base + 4) is True
        assert cal.bookings("atlas") == [
            (base, base + 2, first),
            (base + 2, base + 3, second),
        ]
        assert cal.move(first, base + 5, base + 6) is True
        assert cal.bookings("atlas") == [
            (base + 2, base + 3, second),
            (base + 5, base + 6, first),
        ]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected failure")
