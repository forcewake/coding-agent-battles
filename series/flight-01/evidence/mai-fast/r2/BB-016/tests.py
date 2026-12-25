"""Contract-level tests for the booking calendar."""


def test_unique_hashable_ids_and_life(new_calendar):
    cal = new_calendar()
    first = cal.book("blue", 1, 2)
    second = cal.book("blue", 3, 4)
    assert first is not None
    assert second is not None
    assert first != second
    try:
        hash(first)
        hash(second)
    except Exception:
        raise AssertionError("booking ids must be hashable")

    assert cal.cancel(first)
    assert not cal.cancel(first)
    replacement = cal.book("blue", 1, 2)
    assert replacement is not None
    assert replacement != first


def test_overlap_and_half_open_intervals(new_calendar):
    cal = new_calendar()
    first = cal.book("main", 10, 20)
    assert first is not None

    assert cal.book("main", 20, 25) is not None
    assert cal.book("main", 25, 30) is not None
    assert cal.book("main", 19, 21) is None
    assert cal.book("main", 5, 10) is not None
    assert cal.book("main", 0, 5) is not None


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    a = cal.book("room-a", 10, 20)
    b = cal.book("room-b", 10, 20)
    assert a is not None
    assert b is not None

    assert not cal.is_free("room-a", 10, 20)
    assert not cal.is_free("room-b", 10, 20)
    assert cal.is_free("room-c", 10, 20)


def test_cancel_active_and_unknown(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("x", 1, 4)
    assert booking_id is not None

    assert cal.cancel(booking_id)
    assert not cal.cancel(booking_id)
    assert cal.is_free("x", 1, 4)
    assert not cal.cancel(object())


def test_move_active_booking_and_self_conflict(new_calendar):
    cal = new_calendar()
    first = cal.book("x", 1, 3)
    second = cal.book("x", 5, 7)
    assert first is not None
    assert second is not None

    assert cal.move(first, 1, 3)
    assert cal.move(first, 3, 5)
    assert cal.bookings("x") == [(3, 5, first), (5, 7, second)]


def test_move_rejected_conflict_changes_nothing(new_calendar):
    cal = new_calendar()
    first = cal.book("x", 1, 3)
    second = cal.book("x", 5, 7)
    assert first is not None
    assert second is not None

    before = cal.bookings("x")
    assert not cal.move(second, 2, 6)
    assert cal.bookings("x") == before


def test_move_inactive_is_false(new_calendar):
    cal = new_calendar()
    active = cal.book("x", 1, 2)
    assert active is not None
    unknown = object()
    assert not cal.move(unknown, 10, 11)
    assert cal.bookings("x") == [(1, 2, active)]


def test_is_free_boundary_cases(new_calendar):
    cal = new_calendar()
    assert cal.book("x", 10, 20) is not None
    assert cal.book("x", 20, 30) is not None

    assert cal.is_free("x", 0, 10)
    assert not cal.is_free("x", 9, 11)
    assert not cal.is_free("x", 19, 20)
    assert not cal.is_free("x", 20, 21)
    assert not cal.is_free("x", 29, 31)
    assert cal.is_free("x", 30, 31)


def test_bookings_sorted_and_returns_new_list(new_calendar):
    cal = new_calendar()
    late = cal.book("x", 5, 6)
    early = cal.book("x", 1, 2)
    middle = cal.book("x", 3, 4)
    assert late is not None
    assert early is not None
    assert middle is not None

    first = cal.bookings("x")
    assert isinstance(first, list)
    assert len(first) == 3
    assert [entry[0] for entry in first] == [1, 3, 5]
    assert set(first) == set([(1, 2, early), (3, 4, middle), (5, 6, late)])

    first.pop()
    second = cal.bookings("x")
    assert len(second) == 3


def test_cancelled_booking_is_removed_from_bookings(new_calendar):
    cal = new_calendar()
    first = cal.book("x", 1, 2)
    second = cal.book("x", 3, 4)
    assert first is not None
    assert second is not None

    assert cal.cancel(first)
    assert cal.bookings("x") == [(3, 4, second)]


def test_invalid_book_values_raise_and_change_nothing(new_calendar):
    cal = new_calendar()
    existing = cal.book("x", 1, 2)
    assert existing is not None

    for start, end in [(3, 3), (4, 2), (-5, -6)]:
        try:
            cal.book("x", start, end)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("invalid book interval raised the wrong exception")
        else:
            raise AssertionError("invalid book interval did not raise")
        assert cal.bookings("x") == [(1, 2, existing)]


def test_invalid_move_values_raise_before_any_lookup(new_calendar):
    cal = new_calendar()
    existing = cal.book("x", 1, 2)
    assert existing is not None

    for start, end in [(7, 7), (8, 7)]:
        try:
            cal.move(object(), start, end)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("invalid move interval raised the wrong exception")
        else:
            raise AssertionError("invalid move interval did not raise")
        assert cal.bookings("x") == [(1, 2, existing)]


def test_invalid_is_free_values_raise(new_calendar):
    cal = new_calendar()

    for start, end in [(5, 5), (6, 5), (-2, -3)]:
        try:
            cal.is_free("x", start, end)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("invalid is_free interval raised the wrong exception")
        else:
            raise AssertionError("invalid is_free interval did not raise")


def test_invalid_move_does_not_change_active_booking(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("x", 1, 4)
    assert booking_id is not None

    try:
        cal.move(booking_id, 4, 4)
    except ValueError:
        pass
    except Exception:
        raise AssertionError("invalid move interval raised the wrong exception")
    else:
        raise AssertionError("invalid move interval did not raise")

    assert cal.bookings("x") == [(1, 4, booking_id)]
