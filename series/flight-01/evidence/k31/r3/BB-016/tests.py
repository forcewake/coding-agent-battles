"""Behavioral tests for the booking calendar contract."""


def expect_value_error(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_book_rejects_every_overlap_shape_atomically(new_calendar):
    cal = new_calendar()
    original = cal.book("atlas", 10, 20)
    assert original is not None
    before = cal.bookings("atlas")
    overlaps = [(10, 20), (5, 25), (12, 18), (5, 15), (15, 25), (10, 15), (15, 20)]
    for start, end in overlaps:
        assert cal.book("atlas", start, end) is None
        assert cal.bookings("atlas") == before
    assert cal.book("atlas", 0, 10) is not None
    assert cal.book("atlas", 20, 30) is not None
    assert cal.book("another", 10, 20) is not None


def test_is_free_uses_half_open_overlap_and_room(new_calendar):
    cal = new_calendar()
    assert cal.book("atlas", 10, 20) is not None
    overlaps = [(10, 20), (5, 25), (12, 18), (5, 15), (15, 25), (10, 15), (15, 20)]
    for start, end in overlaps:
        assert not cal.is_free("atlas", start, end)
    for start, end in [(0, 10), (20, 30), (0, 5), (25, 30)]:
        assert cal.is_free("atlas", start, end)
    assert cal.is_free("another", 10, 20)


def test_book_validates_before_checking_conflicts(new_calendar):
    cal = new_calendar()
    assert cal.book("atlas", 10, 20) is not None
    before = cal.bookings("atlas")
    for room in ["atlas", "empty"]:
        for start, end in [(10, 10), (20, 10), (0, 0), (-5, -10)]:
            expect_value_error(lambda room=room, start=start, end=end: cal.book(room, start, end))
    assert cal.bookings("atlas") == before
    assert cal.bookings("empty") == []


def test_is_free_validates_empty_and_reversed_intervals(new_calendar):
    cal = new_calendar()
    assert cal.book("atlas", 10, 20) is not None
    for room in ["atlas", "empty"]:
        for start, end in [(10, 10), (20, 10), (0, 0), (-5, -10)]:
            expect_value_error(lambda room=room, start=start, end=end: cal.is_free(room, start, end))


def test_cancel_releases_only_the_selected_active_booking(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 20, 30)
    assert first is not None and second is not None
    assert cal.cancel(first) is True
    assert cal.cancel(first) is False
    assert cal.cancel(object()) is False
    assert cal.is_free("atlas", 10, 20)
    assert not cal.is_free("atlas", 20, 30)
    assert cal.bookings("atlas") == [(20, 30, second)]

    replacement = cal.book("atlas", 10, 20)
    assert replacement is not None
    assert replacement not in [first, second]
    assert cal.cancel(first) is False
    assert not cal.is_free("atlas", 10, 20)
    later = cal.book("atlas", 30, 40)
    assert later is not None
    assert later not in [first, second, replacement]


def test_move_allows_self_overlap_and_adjacent_bookings(new_calendar):
    cal = new_calendar()
    moved = cal.book("atlas", 10, 20)
    blocker = cal.book("atlas", 30, 40)
    assert moved is not None and blocker is not None
    assert cal.move(moved, 10, 20) is True
    assert cal.move(moved, 12, 18) is True
    assert cal.move(moved, 20, 30) is True
    assert cal.move(moved, 40, 50) is True
    assert cal.bookings("atlas") == [(30, 40, blocker), (40, 50, moved)]
    assert cal.is_free("atlas", 10, 20)


def test_move_rejects_every_overlap_shape_without_changes(new_calendar):
    overlaps = [(30, 40), (20, 50), (32, 38), (20, 35), (35, 50), (30, 35), (35, 40)]
    for start, end in overlaps:
        cal = new_calendar()
        moved = cal.book("atlas", 10, 20)
        blocker = cal.book("atlas", 30, 40)
        assert moved is not None and blocker is not None
        before = cal.bookings("atlas")
        assert cal.move(moved, start, end) is False
        assert cal.bookings("atlas") == before


def test_move_handles_inactive_ids_and_ignores_other_rooms(new_calendar):
    cal = new_calendar()
    moved = cal.book("atlas", 10, 20)
    cancelled = cal.book("atlas", 50, 60)
    elsewhere = cal.book("another", 30, 40)
    assert moved is not None and cancelled is not None and elsewhere is not None
    assert cal.cancel(cancelled) is True
    before = cal.bookings("atlas")
    assert cal.move(cancelled, 20, 25) is False
    assert cal.move(object(), 20, 25) is False
    assert cal.bookings("atlas") == before
    assert cal.move(moved, 30, 40) is True
    assert cal.bookings("atlas") == [(30, 40, moved)]
    assert cal.bookings("another") == [(30, 40, elsewhere)]


def test_move_validates_before_activity_and_conflicts(new_calendar):
    cal = new_calendar()
    moved = cal.book("atlas", 10, 20)
    blocker = cal.book("atlas", 30, 40)
    cancelled = cal.book("atlas", 50, 60)
    assert moved is not None and blocker is not None and cancelled is not None
    assert cal.cancel(cancelled) is True
    before = cal.bookings("atlas")
    for booking_id in [moved, blocker, cancelled]:
        for start, end in [(30, 30), (40, 30), (0, 0)]:
            expect_value_error(lambda booking_id=booking_id, start=start, end=end: cal.move(booking_id, start, end))
    assert cal.bookings("atlas") == before


def test_bookings_are_sorted_scoped_active_and_new_lists(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 30, 35)
    early = cal.book("atlas", 5, 10)
    middle = cal.book("atlas", 15, 20)
    cancelled = cal.book("atlas", 20, 25)
    other = cal.book("another", 0, 100)
    assert None not in [late, early, middle, cancelled, other]
    assert cal.cancel(cancelled) is True
    expected = [(5, 10, early), (15, 20, middle), (30, 35, late)]
    rows = cal.bookings("atlas")
    assert rows == expected
    assert cal.bookings("another") == [(0, 100, other)]
    assert cal.bookings("missing") == []
    rows.clear()
    assert cal.bookings("atlas") == expected


def test_separate_calendars_and_exact_room_names_are_independent(new_calendar):
    first_cal = new_calendar()
    second_cal = new_calendar()
    first = first_cal.book("atlas", 10, 20)
    assert first is not None
    assert second_cal.is_free("atlas", 10, 20)
    second = second_cal.book("atlas", 10, 20)
    assert second is not None
    assert first_cal.book("Atlas", 10, 20) is not None
    assert first_cal.book("atlas ", 10, 20) is not None
    assert first_cal.cancel(first) is True
    assert not second_cal.is_free("atlas", 10, 20)
    assert second_cal.cancel(second) is True
    assert second_cal.is_free("atlas", 10, 20)


def test_negative_and_very_large_integer_times(new_calendar):
    cal = new_calendar()
    negative = cal.book("atlas", -20, -10)
    adjacent = cal.book("atlas", -10, 0)
    huge_start = 10 ** 30
    huge = cal.book("atlas", huge_start, huge_start + 10)
    assert negative is not None and adjacent is not None and huge is not None
    assert not cal.is_free("atlas", -15, -5)
    assert cal.book("atlas", huge_start + 5, huge_start + 15) is None
    assert cal.move(negative, huge_start + 10, huge_start + 20) is True
    assert cal.is_free("atlas", -20, -10)
    assert not cal.is_free("atlas", huge_start + 15, huge_start + 25)
