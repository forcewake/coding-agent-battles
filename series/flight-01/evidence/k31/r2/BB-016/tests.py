"""Behavioural tests for the booking calendar contract."""


def checked(test):
    def run(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception:
            assert False, "calendar raised an unexpected exception"
    return run


def expect_value_error(operation):
    try:
        operation()
    except ValueError:
        return
    except Exception:
        assert False, "operation raised the wrong exception"
    assert False, "operation did not raise ValueError"


@checked
def test_book_overlap_and_half_open_boundaries(new_calendar):
    cal = new_calendar()
    original = cal.book("atlas", 10, 20)
    assert original is not None
    before = [(10, 20, original)]

    for start, end in [(9, 11), (19, 21), (10, 20), (11, 19), (9, 21)]:
        assert cal.book("atlas", start, end) is None
        assert cal.is_free("atlas", start, end) is False
        assert cal.bookings("atlas") == before

    assert cal.is_free("atlas", 0, 10) is True
    assert cal.is_free("atlas", 20, 30) is True
    left = cal.book("atlas", 0, 10)
    right = cal.book("atlas", 20, 30)
    assert left is not None
    assert right is not None
    assert cal.bookings("atlas") == [
        (0, 10, left), (10, 20, original), (20, 30, right)
    ]


@checked
def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    atlas = cal.book("atlas", 10, 20)
    other = cal.book("other", 10, 20)
    assert atlas is not None
    assert other is not None
    assert atlas != other
    assert cal.bookings("atlas") == [(10, 20, atlas)]
    assert cal.bookings("other") == [(10, 20, other)]
    assert cal.bookings("empty") == []
    assert cal.is_free("empty", 10, 20) is True
    assert cal.cancel(atlas) is True
    assert cal.bookings("other") == [(10, 20, other)]
    assert cal.is_free("other", 10, 20) is False


@checked
def test_cancel_and_id_lifetime(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 20, 30)
    assert first is not None and second is not None
    assert cal.cancel(first) is True
    assert cal.cancel(first) is False
    assert cal.cancel(object()) is False
    assert cal.bookings("atlas") == [(20, 30, second)]
    assert cal.is_free("atlas", 0, 10) is True

    replacement = cal.book("atlas", 0, 10)
    assert replacement is not None
    ids = [first, second, replacement]
    assert len(set(ids)) == len(ids)
    assert cal.book("atlas", 0, 10) is None
    assert len(set(ids)) == len(ids)


@checked
def test_successful_move_ignores_itself_and_frees_old_interval(new_calendar):
    cal = new_calendar()
    moving = cal.book("atlas", 10, 20)
    fixed = cal.book("atlas", 30, 40)
    assert cal.move(moving, 10, 20) is True
    assert cal.bookings("atlas") == [(10, 20, moving), (30, 40, fixed)]

    assert cal.move(moving, 20, 30) is True
    assert cal.bookings("atlas") == [(20, 30, moving), (30, 40, fixed)]
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.is_free("atlas", 20, 30) is False
    assert cal.is_free("atlas", 30, 40) is False


@checked
def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    moving = cal.book("atlas", 10, 20)
    fixed = cal.book("atlas", 30, 40)
    before = [(10, 20, moving), (30, 40, fixed)]

    for start, end in [(25, 35), (35, 45), (30, 40), (20, 40), (0, 50)]:
        assert cal.move(moving, start, end) is False
        assert cal.bookings("atlas") == before

    assert cal.move(object(), 40, 50) is False
    assert cal.cancel(moving) is True
    assert cal.move(moving, 40, 50) is False
    assert cal.bookings("atlas") == [(30, 40, fixed)]


@checked
def test_move_stays_in_room_and_reorders_bookings(new_calendar):
    cal = new_calendar()
    moving = cal.book("atlas", 0, 10)
    fixed = cal.book("atlas", 20, 30)
    other = cal.book("other", 40, 50)
    assert cal.move(moving, 40, 50) is True
    assert cal.bookings("atlas") == [(20, 30, fixed), (40, 50, moving)]
    assert cal.bookings("other") == [(40, 50, other)]
    assert cal.is_free("atlas", 0, 10) is True


@checked
def test_invalid_intervals_raise_before_any_other_check(new_calendar):
    cal = new_calendar()
    active = cal.book("atlas", 10, 20)
    cal.book("atlas", 30, 40)
    cancelled = cal.book("atlas", 50, 60)
    assert cal.cancel(cancelled) is True
    before = cal.bookings("atlas")
    unknown = object()

    operations = [
        lambda: cal.book("atlas", 10, 10),
        lambda: cal.book("atlas", 20, 10),
        lambda: cal.book("empty", 5, 5),
        lambda: cal.move(active, 30, 30),
        lambda: cal.move(active, 40, 30),
        lambda: cal.move(cancelled, 5, 5),
        lambda: cal.move(unknown, 7, 6),
        lambda: cal.is_free("atlas", 10, 10),
        lambda: cal.is_free("empty", 20, 10),
    ]
    for operation in operations:
        expect_value_error(operation)
        assert cal.bookings("atlas") == before
        assert cal.bookings("empty") == []


@checked
def test_bookings_returns_fresh_active_lists(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 20, 30)
    early = cal.book("atlas", 0, 10)
    cal.book("other", 5, 15)
    expected = [(0, 10, early), (20, 30, late)]

    first = cal.bookings("atlas")
    second = cal.bookings("atlas")
    assert first == expected
    assert second == expected
    assert first is not second
    first.append((99, 100, object()))
    first.clear()
    assert cal.bookings("atlas") == expected

    assert cal.cancel(early) is True
    assert cal.bookings("atlas") == [(20, 30, late)]
