"""Contract tests for the room booking calendar."""


def expect_value_error(call):
    try:
        call()
    except ValueError:
        return
    except Exception:
        raise AssertionError
    raise AssertionError


def test_booking_overlaps_and_boundaries(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        assert cal.book("atlas", 10, 20) is None
        assert cal.book("atlas", 9, 11) is None
        assert cal.book("atlas", 19, 21) is None
        assert cal.book("atlas", 12, 18) is None
        assert cal.book("atlas", 9, 21) is None
        assert cal.book("atlas", 15, 25) is None

        before = cal.book("atlas", 0, 10)
        after = cal.book("atlas", 20, 30)
        assert before is not None
        assert after is not None
        assert before != first
        assert after != first
        assert after != before
        assert cal.book("atlas", 5, 10) is None
        assert cal.book("atlas", 30, 40) is not None

        birch = cal.book("birch", 10, 20)
        assert birch is not None
        assert birch != first
        assert cal.book("birch", 11, 12) is None

        upper = cal.book("Atlas", 10, 20)
        assert upper is not None
        assert upper != first
        assert cal.book("Atlas", 19, 20) is None

        negative_before = cal.book("negative", -20, -10)
        negative_after = cal.book("negative", -10, 0)
        assert negative_before is not None
        assert negative_after is not None
        assert negative_before != negative_after
        assert cal.book("negative", -15, -12) is None
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_cancel_semantics_and_unique_ids(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("r", 0, 10)
        second = cal.book("r", 10, 20)
        other = cal.book("other", 0, 10)
        assert first is not None
        assert second is not None
        assert other is not None
        assert first != second
        assert first != other
        assert second != other

        assert cal.cancel(first) is True
        assert cal.cancel(first) is False
        assert cal.is_free("r", 0, 10) is True
        assert cal.is_free("r", 10, 20) is False
        assert cal.is_free("other", 0, 10) is False

        replacement = cal.book("r", 0, 10)
        assert replacement is not None
        assert replacement != first
        assert replacement != second
        assert replacement != other

        assert cal.cancel(other) is True
        assert cal.cancel(other) is False
        assert cal.is_free("r", 0, 10) is False
        assert cal.is_free("other", 0, 10) is True
        assert cal.bookings("r") == [(0, 10, replacement), (10, 20, second)]

        assert cal.cancel(second) is True
        assert cal.cancel(second) is False
        assert cal.bookings("r") == [(0, 10, replacement)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_bookings_listing_sort_order_and_fresh_list(new_calendar):
    try:
        cal = new_calendar()
        assert cal.bookings("r") == []

        late = cal.book("r", 30, 40)
        early = cal.book("r", 10, 20)
        middle = cal.book("other", 15, 25)
        last = cal.book("r", 50, 60)
        assert late is not None
        assert early is not None
        assert middle is not None
        assert last is not None

        listed = cal.bookings("r")
        assert listed == [(10, 20, early), (30, 40, late), (50, 60, last)]
        listed.append((70, 80, early))
        listed.reverse()
        listed.clear()
        assert cal.bookings("r") == [(10, 20, early), (30, 40, late), (50, 60, last)]
        assert cal.bookings("other") == [(15, 25, middle)]

        assert cal.cancel(late) is True
        assert cal.bookings("r") == [(10, 20, early), (50, 60, last)]
        assert cal.cancel(last) is True
        assert cal.bookings("r") == [(10, 20, early)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_is_free_overlap_boundaries_rooms_and_cancellation(new_calendar):
    try:
        cal = new_calendar()
        assert cal.is_free("r", 0, 10) is True
        active = cal.book("r", 10, 20)
        assert active is not None
        before = cal.bookings("r")

        assert cal.is_free("r", 0, 10) is True
        assert cal.is_free("r", 20, 30) is True
        assert cal.is_free("r", 10, 20) is False
        assert cal.is_free("r", 12, 14) is False
        assert cal.is_free("r", 9, 11) is False
        assert cal.is_free("r", 19, 21) is False
        assert cal.is_free("r", 5, 25) is False
        assert cal.is_free("other", 10, 20) is True
        assert cal.bookings("r") == before

        assert cal.book("r", 20, 30) is not None
        assert cal.is_free("r", 20, 30) is False
        assert cal.cancel(active) is True
        assert cal.is_free("r", 10, 20) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_success_self_overlap_touching_and_room(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("r", 10, 20)
        other = cal.book("other", 10, 20)
        assert first is not None
        assert other is not None
        assert first != other

        assert cal.move(first, 15, 25) is True
        assert cal.bookings("r") == [(15, 25, first)]
        assert cal.is_free("r", 10, 14) is True
        assert cal.is_free("r", 15, 25) is False
        assert cal.bookings("other") == [(10, 20, other)]

        assert cal.move(first, 15, 25) is True
        assert cal.move(first, 12, 18) is True
        assert cal.bookings("r") == [(12, 18, first)]

        second = cal.book("r", 30, 40)
        assert second is not None
        assert second != first
        assert cal.bookings("r") == [(12, 18, first), (30, 40, second)]

        assert cal.move(first, 40, 50) is True
        assert cal.bookings("r") == [(30, 40, second), (40, 50, first)]
        assert cal.move(first, 20, 30) is True
        assert cal.bookings("r") == [(20, 30, first), (30, 40, second)]

        assert cal.move(first, 25, 35) is False
        assert cal.bookings("r") == [(20, 30, first), (30, 40, second)]
        assert cal.move(second, 25, 30) is False
        assert cal.bookings("r") == [(20, 30, first), (30, 40, second)]

        assert cal.cancel(first) is True
        assert cal.move(first, 0, 5) is False
        assert cal.bookings("r") == [(30, 40, second)]
        assert cal.is_free("r", 0, 5) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_failed_book_and_move_leave_state_unchanged(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("r", 0, 10)
        second = cal.book("r", 10, 20)
        assert first is not None
        assert second is not None
        assert first != second
        before = cal.bookings("r")

        assert cal.book("r", 5, 15) is None
        assert cal.bookings("r") == before
        assert cal.move(first, 5, 15) is False
        assert cal.bookings("r") == before
        assert cal.is_free("r", 0, 10) is False
        assert cal.is_free("r", 10, 20) is False
        assert cal.is_free("r", -5, 0) is True

        assert cal.move(first, -10, -5) is True
        assert cal.bookings("r") == [(-10, -5, first), (10, 20, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_invalid_intervals_raise_value_error(new_calendar):
    try:
        cal = new_calendar()
        active = cal.book("r", 10, 20)
        assert active is not None
        before = cal.bookings("r")

        expect_value_error(lambda: cal.book("r", 10, 10))
        expect_value_error(lambda: cal.book("r", 20, 10))
        expect_value_error(lambda: cal.book("r", 12, 12))
        expect_value_error(lambda: cal.book("fresh", 5, 5))
        expect_value_error(lambda: cal.book("fresh", 6, 5))
        expect_value_error(lambda: cal.move(active, 10, 10))
        expect_value_error(lambda: cal.move(active, 25, 20))
        expect_value_error(lambda: cal.move(active, 15, 15))
        expect_value_error(lambda: cal.is_free("r", 10, 10))
        expect_value_error(lambda: cal.is_free("r", 25, 20))
        expect_value_error(lambda: cal.is_free("fresh", 5, 5))
        expect_value_error(lambda: cal.is_free("r", 12, 12))
        assert cal.bookings("r") == before

        assert cal.cancel(active) is True
        after_cancel = cal.bookings("r")
        expect_value_error(lambda: cal.move(active, 50, 50))
        expect_value_error(lambda: cal.move(active, 55, 50))
        assert cal.bookings("r") == after_cancel
    except AssertionError:
        raise
    except Exception:
        raise AssertionError
