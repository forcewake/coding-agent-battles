"""Contract tests for the room booking calendar."""


def checked(method, *args):
    try:
        return method(*args)
    except Exception as error:
        raise AssertionError("A valid operation raised an exception") from error


def expect_invalid(method, *args):
    try:
        method(*args)
    except ValueError:
        return
    except Exception as error:
        raise AssertionError("An invalid interval must raise ValueError") from error
    raise AssertionError("An invalid interval was accepted")


def book(cal, room, start, end):
    booking_id = checked(cal.book, room, start, end)
    assert booking_id is not None
    return booking_id


def test_overlap_and_half_open_boundaries(new_calendar):
    for start in range(-4, 5):
        for end in range(start + 1, 6):
            cal = checked(new_calendar)
            existing = book(cal, "atlas", -2, 3)
            is_free = end <= -2 or start >= 3
            assert checked(cal.is_free, "atlas", start, end) is is_free
            if is_free:
                added = book(cal, "atlas", start, end)
                assert added != existing
                expected = sorted([(-2, 3, existing), (start, end, added)])
            else:
                assert checked(cal.book, "atlas", start, end) is None
                expected = [(-2, 3, existing)]
            assert checked(cal.bookings, "atlas") == expected


def test_rooms_and_calendars_have_independent_availability(new_calendar):
    cal = checked(new_calendar)
    other = checked(new_calendar)
    start, end = -(10**20), 10**20
    first = book(cal, "Atlas", start, end)
    assert checked(other.is_free, "Atlas", start, end) is True
    second = book(cal, "atlas", start, end)
    third = book(cal, "", start, end)
    assert first != second and first != third and second != third
    assert checked(cal.bookings, "Atlas") == [(start, end, first)]
    assert checked(cal.bookings, "atlas") == [(start, end, second)]
    assert checked(cal.bookings, "") == [(start, end, third)]
    assert checked(cal.cancel, second) is True
    assert checked(cal.is_free, "atlas", start, end) is True
    assert checked(cal.is_free, "Atlas", start, end) is False
    assert checked(cal.is_free, "", start, end) is False
    assert checked(other.bookings, "Atlas") == []


def test_cancel_frees_only_its_booking_and_ids_are_never_reused(new_calendar):
    cal = checked(new_calendar)
    first = book(cal, "atlas", 0, 3)
    neighbor = book(cal, "atlas", 3, 5)
    assert checked(cal.cancel, first) is True
    assert checked(cal.cancel, first) is False
    assert checked(cal.move, first, 9, 10) is False
    assert checked(cal.is_free, "atlas", 0, 3) is True
    assert checked(cal.is_free, "atlas", 3, 5) is False
    replacement = book(cal, "atlas", 0, 3)
    assert replacement != first and replacement != neighbor
    assert checked(cal.cancel, first) is False
    assert checked(cal.move, first, 6, 8) is False
    assert checked(cal.bookings, "atlas") == [(0, 3, replacement), (3, 5, neighbor)]
    assert checked(cal.cancel, replacement) is True
    assert checked(cal.cancel, neighbor) is True
    latest = book(cal, "atlas", 0, 3)
    assert latest != first and latest != replacement and latest != neighbor


def test_move_preserves_identity_and_rolls_back_conflicts(new_calendar):
    cal = checked(new_calendar)
    moving = book(cal, "atlas", 0, 4)
    neighbor = book(cal, "atlas", 6, 9)
    other_room = book(cal, "orion", 9, 14)
    assert checked(cal.move, moving, 0, 4) is True
    assert checked(cal.move, moving, 2, 6) is True
    assert checked(cal.move, moving, 4, 7) is False
    assert checked(cal.move, moving, 6, 9) is False
    assert checked(cal.move, moving, 5, 10) is False
    assert checked(cal.bookings, "atlas") == [(2, 6, moving), (6, 9, neighbor)]
    assert checked(cal.is_free, "atlas", 2, 3) is False
    assert checked(cal.is_free, "atlas", 0, 2) is True
    assert checked(cal.move, moving, 9, 14) is True
    assert checked(cal.bookings, "atlas") == [(6, 9, neighbor), (9, 14, moving)]
    assert checked(cal.bookings, "orion") == [(9, 14, other_room)]
    assert checked(cal.is_free, "atlas", 2, 6) is True
    assert checked(cal.is_free, "atlas", 9, 14) is False
    assert checked(cal.cancel, moving) is True
    assert checked(cal.bookings, "atlas") == [(6, 9, neighbor)]


def test_bookings_are_sorted_and_return_fresh_lists(new_calendar):
    cal = checked(new_calendar)
    empty = checked(cal.bookings, "atlas")
    late = book(cal, "atlas", 15, 20)
    early = book(cal, "atlas", -5, 0)
    middle = book(cal, "atlas", 2, 7)
    assert empty == []
    expected = [(-5, 0, early), (2, 7, middle), (15, 20, late)]
    rows = checked(cal.bookings, "atlas")
    assert isinstance(rows, list) and rows == expected
    checked(rows.clear)
    assert checked(cal.bookings, "atlas") == expected


def test_validation_precedes_lookup_and_conflict_checks(new_calendar):
    cal = checked(new_calendar)
    active = book(cal, "atlas", 0, 10)
    cancelled = book(cal, "atlas", 15, 20)
    missing = object()
    assert checked(cal.cancel, cancelled) is True
    assert checked(cal.cancel, missing) is False
    assert checked(cal.move, missing, 20, 25) is False
    for start, end in [(5, 5), (7, 3), (30, 30), (32, 29)]:
        for room in ("atlas", "unused"):
            expect_invalid(cal.book, room, start, end)
            expect_invalid(cal.is_free, room, start, end)
        for booking_id in (active, cancelled, missing):
            expect_invalid(cal.move, booking_id, start, end)
        assert checked(cal.bookings, "atlas") == [(0, 10, active)]
        assert checked(cal.bookings, "unused") == []
    assert checked(cal.is_free, "atlas", 15, 20) is True
