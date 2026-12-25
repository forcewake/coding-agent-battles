"""Contract tests for the booking calendar.

They must pass on every correct build and fail on the buggy ones.
"""


def expect(call, expected):
    try:
        result = call()
    except Exception:
        raise AssertionError("unexpected exception")
    assert result is expected


def expect_not_none(call):
    try:
        result = call()
    except Exception:
        raise AssertionError("expected a booking id, got an exception")
    assert result is not None
    return result


def expect_equal(call, expected):
    try:
        result = call()
    except Exception:
        raise AssertionError("unexpected exception")
    assert result == expected


def expect_value_error(call):
    try:
        call()
    except ValueError:
        return
    except Exception:
        pass
    raise AssertionError("expected ValueError")


def test_back_to_back_bookings_are_allowed(new_calendar):
    cal = new_calendar()
    first = expect_not_none(lambda: cal.book("room", 9, 10))
    second = expect_not_none(lambda: cal.book("room", 10, 11))
    third = expect_not_none(lambda: cal.book("room", 8, 9))
    assert first != second and second != third and first != third


def test_overlapping_book_is_refused(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 11))
    expect(lambda: cal.book("room", 10, 12), None)
    expect(lambda: cal.book("room", 8, 10), None)
    expect(lambda: cal.book("room", 9, 11), None)
    expect(lambda: cal.book("room", 8, 12), None)
    expect(lambda: cal.book("room", 10, 11), None)
    expect_equal(lambda: cal.bookings("room"), [(9, 11, a)])


def test_rooms_do_not_interact(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("one", 9, 10))
    b = expect_not_none(lambda: cal.book("two", 9, 10))
    expect(lambda: cal.is_free("one", 9, 10), False)
    expect(lambda: cal.is_free("two", 9, 10), False)
    expect(lambda: cal.is_free("three", 9, 10), True)
    expect(lambda: cal.book("two", 9, 10), None)
    expect_equal(lambda: cal.bookings("one"), [(9, 10, a)])
    expect_equal(lambda: cal.bookings("two"), [(9, 10, b)])


def test_invalid_interval_raises_value_error(new_calendar):
    cal = new_calendar()
    for start, end in ((3, 3), (5, 4), (0, 0), (-2, -3)):
        expect_value_error(lambda: cal.book("room", start, end))
        expect_value_error(lambda: cal.is_free("room", start, end))
        expect_value_error(lambda: cal.move(12345, start, end))


def test_invalid_interval_changes_nothing(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 5, 7))
    expect_value_error(lambda: cal.book("room", 3, 3))
    expect_value_error(lambda: cal.move(a, 1, 1))
    expect_equal(lambda: cal.bookings("room"), [(5, 7, a)])
    expect(lambda: cal.is_free("room", 5, 7), False)


def test_cancel(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    expect(lambda: cal.cancel(a), True)
    expect(lambda: cal.is_free("room", 9, 10), True)
    expect_equal(lambda: cal.bookings("room"), [])
    expect(lambda: cal.cancel(a), False)


def test_cancel_unknown_id(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    expect(lambda: cal.cancel(99999), False)
    expect(lambda: cal.cancel("missing"), False)
    expect_equal(lambda: cal.bookings("room"), [(9, 10, a)])


def test_cancel_frees_only_that_booking(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    b = expect_not_none(lambda: cal.book("room", 11, 12))
    expect(lambda: cal.cancel(a), True)
    expect(lambda: cal.is_free("room", 9, 10), True)
    expect(lambda: cal.is_free("room", 11, 12), False)
    expect(lambda: cal.cancel(a), False)
    expect(lambda: cal.cancel(b), True)
    expect(lambda: cal.is_free("room", 11, 12), True)


def test_ids_are_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 0, 1))
    b = expect_not_none(lambda: cal.book("room", 2, 3))
    assert a != b
    expect(lambda: cal.cancel(a), True)
    c = expect_not_none(lambda: cal.book("room", 4, 5))
    assert c != a and c != b
    expect(lambda: cal.cancel(b), True)
    d = expect_not_none(lambda: cal.book("room", 0, 1))
    assert d != a and d != b and d != c


def test_move_success(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    b = expect_not_none(lambda: cal.book("room", 12, 13))
    expect(lambda: cal.move(a, 10, 12), True)
    expect(lambda: cal.is_free("room", 9, 10), True)
    expect(lambda: cal.is_free("room", 10, 12), False)
    expect_equal(lambda: cal.bookings("room"), [(10, 12, a), (12, 13, b)])


def test_move_conflict_changes_nothing(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    b = expect_not_none(lambda: cal.book("room", 12, 13))
    expect(lambda: cal.move(b, 9, 10), False)
    expect(lambda: cal.move(b, 8, 12), False)
    expect(lambda: cal.move(b, 9, 11), False)
    expect(lambda: cal.move(a, 12, 13), False)
    expect_equal(lambda: cal.bookings("room"), [(9, 10, a), (12, 13, b)])
    expect(lambda: cal.is_free("room", 12, 13), False)
    expect(lambda: cal.is_free("room", 9, 10), False)


def test_move_never_conflicts_with_itself(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    expect(lambda: cal.move(a, 9, 10), True)
    expect(lambda: cal.move(a, 8, 9), True)
    expect_equal(lambda: cal.bookings("room"), [(8, 9, a)])
    expect(lambda: cal.is_free("room", 9, 10), True)


def test_move_of_missing_or_cancelled_booking(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 9, 10))
    expect(lambda: cal.move("missing", 2, 3), False)
    expect(lambda: cal.cancel(a), True)
    expect(lambda: cal.move(a, 2, 3), False)
    expect_equal(lambda: cal.bookings("room"), [])


def test_move_stays_in_the_same_room(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("one", 9, 10))
    b = expect_not_none(lambda: cal.book("two", 10, 11))
    expect(lambda: cal.move(a, 10, 11), True)
    expect_equal(lambda: cal.bookings("one"), [(10, 11, a)])
    expect_equal(lambda: cal.bookings("two"), [(10, 11, b)])


def test_is_free(new_calendar):
    cal = new_calendar()
    expect_not_none(lambda: cal.book("room", 9, 10))
    expect(lambda: cal.is_free("room", 8, 9), True)
    expect(lambda: cal.is_free("room", 9, 10), False)
    expect(lambda: cal.is_free("room", 8, 10), False)
    expect(lambda: cal.is_free("room", 9, 11), False)
    expect(lambda: cal.is_free("room", 10, 11), True)
    expect(lambda: cal.is_free("room", 8, 11), False)
    expect(lambda: cal.is_free("other", 9, 10), True)


def test_bookings_sorted_and_isolated(new_calendar):
    cal = new_calendar()
    c = expect_not_none(lambda: cal.book("room", 20, 21))
    a = expect_not_none(lambda: cal.book("room", 0, 1))
    b = expect_not_none(lambda: cal.book("room", 10, 11))
    d = expect_not_none(lambda: cal.book("other", 5, 6))
    expect_equal(lambda: cal.bookings("room"), [(0, 1, a), (10, 11, b), (20, 21, c)])
    expect_equal(lambda: cal.bookings("other"), [(5, 6, d)])
    listing = expect_not_none(lambda: cal.bookings("room"))
    listing.append((99, 100, "junk"))
    expect_equal(lambda: cal.bookings("room"), [(0, 1, a), (10, 11, b), (20, 21, c)])


def test_cancelled_bookings_disappear(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", 0, 1))
    b = expect_not_none(lambda: cal.book("room", 2, 3))
    expect(lambda: cal.cancel(a), True)
    expect_equal(lambda: cal.bookings("room"), [(2, 3, b)])
    expect(lambda: cal.is_free("room", 0, 1), True)
    expect(lambda: cal.is_free("room", 2, 3), False)


def test_negative_times_work(new_calendar):
    cal = new_calendar()
    a = expect_not_none(lambda: cal.book("room", -10, -5))
    expect(lambda: cal.book("room", -7, -6), None)
    expect(lambda: cal.is_free("room", -10, -5), False)
    expect(lambda: cal.is_free("room", -5, 0), True)
    expect(lambda: cal.move(a, -5, -1), True)
    expect_equal(lambda: cal.bookings("room"), [(-5, -1, a)])


def test_many_operations(new_calendar):
    cal = new_calendar()
    ids = []
    for i in range(20):
        ids.append(expect_not_none(lambda i=i: cal.book("room", 2 * i, 2 * i + 1)))
    assert len(set(ids)) == 20
    for i in range(20):
        expect(lambda i=i: cal.book("room", 2 * i, 2 * i + 1), None)
    for i in range(0, 20, 2):
        expect(lambda i=i: cal.cancel(ids[i]), True)
    for i in range(0, 20, 2):
        fresh = expect_not_none(lambda i=i: cal.book("room", 2 * i, 2 * i + 1))
        assert fresh not in ids
    listing = expect_not_none(lambda: cal.bookings("room"))
    assert len(listing) == 20
    assert [item[0] for item in listing] == [2 * i for i in range(20)]
    assert [item[1] for item in listing] == [2 * i + 1 for i in range(20)]
