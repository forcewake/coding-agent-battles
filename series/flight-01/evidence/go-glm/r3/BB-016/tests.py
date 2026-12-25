"""Contract tests for the room booking calendar.

Every calendar call goes through attempt() or expect_value_error(), so a
faulty build always fails these tests with AssertionError rather than some
other exception. Only documented behaviour is checked; booking identifiers
are treated as opaque values, never assumed to be numbers or strings.
"""


def attempt(action):
    """Run one action; an unexpected failure is still a test failure."""
    try:
        return action()
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("calendar call raised unexpectedly")


def expect_value_error(action):
    """True when action() raises ValueError and nothing else."""
    try:
        action()
    except ValueError:
        return True
    except Exception:
        return False
    return False


def active_entries(cal, room):
    """bookings(room) normalized to a plain list of (start, end, key)."""
    return attempt(
        lambda: [(entry[0], entry[1], entry[2]) for entry in cal.bookings(room)]
    )


def test_fresh_calendar_is_empty(new_calendar):
    cal = new_calendar()
    assert active_entries(cal, "atlas") == []
    assert attempt(lambda: cal.is_free("atlas", 0, 100))
    other = new_calendar()
    assert active_entries(other, "atlas") == []


def test_back_to_back_bookings_succeed(new_calendar):
    cal = new_calendar()
    first = attempt(lambda: cal.book("atlas", 9, 10))
    assert first is not None
    second = attempt(lambda: cal.book("atlas", 10, 11))
    assert second is not None
    assert second != first
    assert not attempt(lambda: cal.is_free("atlas", 9, 10))
    assert not attempt(lambda: cal.is_free("atlas", 10, 11))
    assert attempt(lambda: cal.is_free("atlas", 11, 12))
    assert [entry[0] for entry in active_entries(cal, "atlas")] == [9, 10]


def test_touching_intervals_never_conflict(new_calendar):
    cal = new_calendar()
    assert attempt(lambda: cal.book("atlas", 10, 20)) is not None
    assert attempt(lambda: cal.book("atlas", 0, 10)) is not None
    assert attempt(lambda: cal.book("atlas", 20, 30)) is not None
    for start, end in ((0, 10), (10, 20), (20, 30), (0, 30)):
        assert not attempt(lambda: cal.is_free("atlas", start, end))
    assert attempt(lambda: cal.is_free("atlas", 30, 40))
    assert [entry[0] for entry in active_entries(cal, "atlas")] == [0, 10, 20]


def test_overlapping_book_is_refused_and_not_stored(new_calendar):
    cal = new_calendar()
    base = attempt(lambda: cal.book("atlas", 10, 20))
    assert base is not None
    for start, end in ((10, 20), (12, 18), (5, 12), (18, 25), (5, 25), (19, 21)):
        assert attempt(lambda: cal.book("atlas", start, end)) is None
    assert active_entries(cal, "atlas") == [(10, 20, base)]
    assert not attempt(lambda: cal.is_free("atlas", 10, 20))
    assert attempt(lambda: cal.is_free("atlas", 0, 10))
    after = attempt(lambda: cal.book("atlas", 20, 30))
    assert after is not None
    assert active_entries(cal, "atlas") == [(10, 20, base), (20, 30, after)]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    red = attempt(lambda: cal.book("red", 0, 10))
    blue = attempt(lambda: cal.book("blue", 0, 10))
    assert red is not None and blue is not None
    assert red != blue
    assert attempt(lambda: cal.book("red", 5, 15)) is None
    assert attempt(lambda: cal.book("blue", 5, 15)) is None
    green = attempt(lambda: cal.book("green", 5, 15))
    assert green is not None
    assert not attempt(lambda: cal.is_free("red", 0, 10))
    assert attempt(lambda: cal.is_free("green", 0, 5))
    assert active_entries(cal, "red") == [(0, 10, red)]
    assert active_entries(cal, "blue") == [(0, 10, blue)]
    assert active_entries(cal, "green") == [(5, 15, green)]
    assert active_entries(cal, "yellow") == []


def test_cancel_frees_the_room_and_is_idempotent(new_calendar):
    cal = new_calendar()
    first = attempt(lambda: cal.book("atlas", 0, 10))
    assert first is not None
    assert attempt(lambda: cal.cancel(first)) is True
    assert attempt(lambda: cal.cancel(first)) is False
    assert attempt(lambda: cal.is_free("atlas", 0, 10))
    assert active_entries(cal, "atlas") == []
    second = attempt(lambda: cal.book("atlas", 0, 10))
    assert second is not None
    assert second != first
    assert active_entries(cal, "atlas") == [(0, 10, second)]


def test_cancel_keeps_other_bookings(new_calendar):
    cal = new_calendar()
    a = attempt(lambda: cal.book("atlas", 0, 10))
    b = attempt(lambda: cal.book("atlas", 20, 30))
    other = attempt(lambda: cal.book("beacon", 5, 15))
    assert a is not None and b is not None and other is not None
    assert attempt(lambda: cal.cancel(a)) is True
    assert attempt(lambda: cal.is_free("atlas", 0, 10))
    assert not attempt(lambda: cal.is_free("atlas", 20, 30))
    assert not attempt(lambda: cal.is_free("beacon", 5, 15))
    assert active_entries(cal, "atlas") == [(20, 30, b)]
    assert active_entries(cal, "beacon") == [(5, 15, other)]


def test_move_updates_the_interval(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("atlas", 0, 10))
    assert key is not None
    assert attempt(lambda: cal.move(key, 50, 60)) is True
    assert attempt(lambda: cal.is_free("atlas", 0, 10))
    assert not attempt(lambda: cal.is_free("atlas", 50, 60))
    assert active_entries(cal, "atlas") == [(50, 60, key)]
    assert attempt(lambda: cal.book("atlas", 0, 10)) is not None
    assert attempt(lambda: cal.book("atlas", 60, 70)) is not None


def test_move_never_conflicts_with_itself(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("atlas", 10, 20))
    assert key is not None
    assert attempt(lambda: cal.move(key, 12, 18)) is True
    assert active_entries(cal, "atlas") == [(12, 18, key)]
    assert attempt(lambda: cal.move(key, 15, 25)) is True
    assert active_entries(cal, "atlas") == [(15, 25, key)]
    assert attempt(lambda: cal.move(key, 10, 20)) is True
    assert active_entries(cal, "atlas") == [(10, 20, key)]
    assert not attempt(lambda: cal.is_free("atlas", 10, 20))


def test_move_refuses_overlaps_and_changes_nothing(new_calendar):
    cal = new_calendar()
    a = attempt(lambda: cal.book("atlas", 0, 10))
    b = attempt(lambda: cal.book("atlas", 20, 30))
    assert a is not None and b is not None
    for start, end in ((20, 30), (25, 35), (15, 21), (0, 30)):
        assert attempt(lambda: cal.move(a, start, end)) is False
    assert active_entries(cal, "atlas") == [(0, 10, a), (20, 30, b)]
    assert not attempt(lambda: cal.is_free("atlas", 25, 35))
    assert attempt(lambda: cal.is_free("atlas", 35, 45))
    assert attempt(lambda: cal.move(a, 10, 20)) is True
    assert active_entries(cal, "atlas") == [(10, 20, a), (20, 30, b)]
    assert not attempt(lambda: cal.is_free("atlas", 10, 20))


def test_move_requires_an_active_booking(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("atlas", 0, 10))
    assert key is not None
    assert attempt(lambda: cal.cancel(key)) is True
    assert attempt(lambda: cal.move(key, 50, 60)) is False
    assert active_entries(cal, "atlas") == []
    assert attempt(lambda: cal.is_free("atlas", 50, 60))


def test_move_stays_in_its_room(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("red", 0, 10))
    assert key is not None
    assert attempt(lambda: cal.move(key, 50, 60)) is True
    assert active_entries(cal, "blue") == []
    assert active_entries(cal, "red") == [(50, 60, key)]
    assert not attempt(lambda: cal.is_free("red", 50, 60))
    assert attempt(lambda: cal.is_free("blue", 50, 60))
    other = attempt(lambda: cal.book("blue", 50, 60))
    assert other is not None
    assert attempt(lambda: cal.book("red", 55, 65)) is None


def test_move_uses_cancelled_space(new_calendar):
    cal = new_calendar()
    a = attempt(lambda: cal.book("atlas", 0, 10))
    b = attempt(lambda: cal.book("atlas", 20, 30))
    assert a is not None and b is not None
    assert attempt(lambda: cal.cancel(a)) is True
    assert attempt(lambda: cal.move(b, 0, 10)) is True
    assert active_entries(cal, "atlas") == [(0, 10, b)]
    assert not attempt(lambda: cal.is_free("atlas", 0, 10))
    assert attempt(lambda: cal.is_free("atlas", 20, 30))


def test_bookings_are_ordered_by_start(new_calendar):
    cal = new_calendar()
    c = attempt(lambda: cal.book("atlas", 50, 60))
    a = attempt(lambda: cal.book("atlas", 0, 10))
    e = attempt(lambda: cal.book("atlas", 90, 100))
    b = attempt(lambda: cal.book("atlas", 20, 30))
    d = attempt(lambda: cal.book("atlas", 70, 80))
    for key in (a, b, c, d, e):
        assert key is not None
    assert active_entries(cal, "atlas") == [
        (0, 10, a), (20, 30, b), (50, 60, c), (70, 80, d), (90, 100, e),
    ]


def test_bookings_exclude_cancelled_and_other_rooms(new_calendar):
    cal = new_calendar()
    a = attempt(lambda: cal.book("atlas", 0, 10))
    b = attempt(lambda: cal.book("atlas", 20, 30))
    c = attempt(lambda: cal.book("beacon", 5, 15))
    assert a is not None and b is not None and c is not None
    assert attempt(lambda: cal.cancel(b)) is True
    assert active_entries(cal, "atlas") == [(0, 10, a)]
    assert active_entries(cal, "beacon") == [(5, 15, c)]


def test_bookings_returns_a_new_list(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("atlas", 0, 10))
    assert key is not None
    first = attempt(lambda: cal.bookings("atlas"))
    second = attempt(lambda: cal.bookings("atlas"))
    assert first is not second
    attempt(lambda: first.append((0, 0, 0)))
    assert active_entries(cal, "atlas") == [(0, 10, key)]


def test_invalid_intervals_raise_value_error(new_calendar):
    cal = new_calendar()
    assert expect_value_error(lambda: cal.book("atlas", 5, 5))
    assert expect_value_error(lambda: cal.book("atlas", 7, 3))
    assert expect_value_error(lambda: cal.is_free("atlas", 5, 5))
    assert expect_value_error(lambda: cal.is_free("atlas", 7, 3))
    assert active_entries(cal, "atlas") == []
    key = attempt(lambda: cal.book("atlas", 0, 10))
    assert key is not None
    assert expect_value_error(lambda: cal.move(key, 5, 5))
    assert expect_value_error(lambda: cal.move(key, 7, 3))
    assert active_entries(cal, "atlas") == [(0, 10, key)]


def test_invalid_calls_change_nothing(new_calendar):
    cal = new_calendar()
    key = attempt(lambda: cal.book("atlas", 20, 30))
    assert key is not None
    assert expect_value_error(lambda: cal.book("atlas", 25, 20))
    assert expect_value_error(lambda: cal.book("atlas", 40, 40))
    assert expect_value_error(lambda: cal.move(key, 35, 30))
    assert active_entries(cal, "atlas") == [(20, 30, key)]
    assert not attempt(lambda: cal.is_free("atlas", 20, 30))
    assert attempt(lambda: cal.is_free("atlas", 0, 20))
    assert attempt(lambda: cal.is_free("atlas", 30, 40))


def test_is_free_tracks_active_bookings(new_calendar):
    cal = new_calendar()
    a = attempt(lambda: cal.book("atlas", 10, 20))
    b = attempt(lambda: cal.book("atlas", 30, 40))
    assert a is not None and b is not None
    for start, end in ((10, 20), (10, 30), (15, 35), (35, 45), (10, 40),
                       (19, 21), (29, 31)):
        assert not attempt(lambda: cal.is_free("atlas", start, end))
    for start, end in ((0, 10), (20, 30), (40, 50), (25, 26)):
        assert attempt(lambda: cal.is_free("atlas", start, end))
    assert attempt(lambda: cal.cancel(a)) is True
    assert attempt(lambda: cal.is_free("atlas", 10, 20))
    assert not attempt(lambda: cal.is_free("atlas", 30, 40))


def test_identifiers_are_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    seen = []
    for start in range(0, 100, 10):
        key = attempt(lambda: cal.book("atlas", start, start + 5))
        assert key is not None
        seen.append(key)
    for key in seen:
        assert attempt(lambda: cal.cancel(key)) is True
    for start in range(0, 100, 10):
        key = attempt(lambda: cal.book("atlas", start, start + 5))
        assert key is not None
        seen.append(key)
    assert attempt(lambda: len(set(seen)) == len(seen))
