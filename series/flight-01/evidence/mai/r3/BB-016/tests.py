"""Behavioral tests for the room booking calendar contract."""


def test_opaque_ids_and_room_isolation(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("boreal", 10, 20)

    assert first is not None
    assert second is not None
    assert first != second
    assert len({first, second}) == 2
    assert cal.bookings("atlas") == [(10, 20, first)]
    assert cal.bookings("boreal") == [(10, 20, second)]


def test_half_open_overlap_boundaries(new_calendar):
    cal = new_calendar()
    middle = cal.book("atlas", 10, 20)
    before = cal.book("atlas", 5, 10)
    after = cal.book("atlas", 20, 25)

    assert middle is not None and before is not None and after is not None
    assert cal.book("atlas", 9, 11) is None
    assert cal.book("atlas", 19, 21) is None
    assert cal.book("atlas", 10, 20) is None
    assert cal.book("atlas", 12, 18) is None
    assert cal.book("atlas", 0, 30) is None
    assert cal.bookings("atlas") == [(5, 10, before), (10, 20, middle), (20, 25, after)]


def test_is_free_uses_half_open_intervals_and_room(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", -5, 5)
    assert booking is not None

    assert cal.is_free("atlas", -10, -5) is True
    assert cal.is_free("atlas", 5, 10) is True
    assert cal.is_free("atlas", -6, -4) is False
    assert cal.is_free("atlas", 4, 6) is False
    assert cal.is_free("atlas", -1, 1) is False
    assert cal.is_free("atlas", -5, 5) is False
    assert cal.is_free("boreal", -5, 5) is True


def test_bookings_are_sorted_and_returned_as_a_copy(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 40, 45)
    early = cal.book("atlas", -5, 0)
    middle = cal.book("atlas", 10, 15)
    expected = [(-5, 0, early), (10, 15, middle), (40, 45, late)]

    first = cal.bookings("atlas")
    assert isinstance(first, list)
    assert first == expected
    first.clear()
    assert cal.bookings("atlas") == expected
    assert cal.bookings("missing") == []


def test_cancel_only_active_booking_and_frees_interval(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)
    assert booking is not None
    assert cal.cancel(booking) is True
    assert cal.cancel(booking) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True

    replacement = cal.book("atlas", 0, 10)
    assert replacement is not None
    assert replacement != booking


def test_failed_book_does_not_change_bookings(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 20)
    expected = cal.bookings("atlas")

    assert cal.book("atlas", 15, 16) is None
    assert cal.bookings("atlas") == expected
    assert cal.is_free("atlas", 20, 21) is True
    assert booking is not None


def test_move_can_use_its_own_old_interval(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 20)
    assert booking is not None
    assert cal.move(booking, 10, 20) is True
    assert cal.move(booking, 12, 18) is True
    assert cal.bookings("atlas") == [(12, 18, booking)]
    assert cal.is_free("atlas", 10, 12) is True
    assert cal.is_free("atlas", 18, 20) is True


def test_failed_move_is_atomic(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 20, 30)
    expected = [(0, 10, first), (20, 30, second)]

    assert cal.move(first, 15, 25) is False
    assert cal.bookings("atlas") == expected
    assert cal.is_free("atlas", 15, 20) is True
    assert cal.is_free("atlas", 0, 10) is False

    assert cal.move(first, 10, 20) is True
    assert cal.bookings("atlas") == [(10, 20, first), (20, 30, second)]


def test_move_does_not_reactivate_or_cross_rooms(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    other = cal.book("boreal", 0, 10)
    assert first is not None and other is not None
    assert cal.cancel(first) is True

    assert cal.move(first, 5, 15) is False
    assert cal.bookings("atlas") == []
    assert cal.bookings("boreal") == [(0, 10, other)]


def test_invalid_book_is_rejected_without_mutation(new_calendar):
    cal = new_calendar()
    existing = cal.book("atlas", 0, 10)

    for start, end in ((10, 10), (11, 10)):
        try:
            cal.book("atlas", start, end)
        except ValueError:
            pass
        except Exception:
            assert False
        else:
            assert False

    assert cal.bookings("atlas") == [(0, 10, existing)]


def test_invalid_move_is_value_error_before_inactive_check(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)
    assert cal.cancel(booking) is True

    try:
        cal.move(booking, 3, 3)
    except ValueError:
        pass
    except Exception:
        assert False
    else:
        assert False

    assert cal.bookings("atlas") == []


def test_invalid_is_free_raises_value_error_without_mutation(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)

    try:
        cal.is_free("atlas", 12, 11)
    except ValueError:
        pass
    except Exception:
        assert False
    else:
        assert False

    assert cal.bookings("atlas") == [(0, 10, booking)]
