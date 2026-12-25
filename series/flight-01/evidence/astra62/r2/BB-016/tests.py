def exercise_calendar(cal):
    active = {}
    issued = set()
    rooms = ("atlas", "Atlas", "")

    def entries(room):
        return sorted((start, end, key) for key, (r, start, end) in active.items()
                      if r == room)

    def free(room, start, end, skip=None):
        return all(key == skip or r != room or end <= left or start >= right
                   for key, (r, left, right) in active.items())

    def check():
        for room in rooms:
            assert cal.bookings(room) == entries(room)
            points = {-12, -1, 0, 1, 24}
            for start, end, key in entries(room):
                points.update((start - 1, start, start + 1, end - 1, end, end + 1))
            for left in points:
                for right in points:
                    if left < right:
                        assert cal.is_free(room, left, right) == free(room, left, right)

    def book(room, start, end):
        expected = free(room, start, end)
        key = cal.book(room, start, end)
        if expected:
            assert key is not None and key not in issued
            issued.add(key)
            active[key] = (room, start, end)
        else:
            assert key is None
        check()
        return key

    def move(key, start, end):
        expected = key in active and free(active[key][0], start, end, key)
        assert cal.move(key, start, end) == expected
        if expected:
            active[key] = (active[key][0], start, end)
        check()

    def cancel(key):
        assert cal.cancel(key) == (key in active)
        active.pop(key, None)
        check()

    check()
    mid = book("atlas", 0, 5)
    right = book("atlas", 5, 12)
    left = book("atlas", -8, 0)
    other = book("Atlas", 0, 5)
    book("", 2, 3)
    for start, end in ((0, 5), (1, 2), (-9, 15), (-1, 1), (10, 14), (3, 7)):
        book("atlas", start, end)

    snapshot = cal.bookings("atlas")
    snapshot.clear()
    check()
    snapshot = cal.bookings("atlas")
    prior = list(snapshot)
    move(mid, 0, 5)
    move(mid, -1, 4)
    move(mid, 3, 8)
    move(mid, 12, 14)
    assert snapshot == prior
    move(right, 3, 11)
    move(right, 3, 12)
    move(right, 4, 8)
    move(right, 9, 13)
    move(left, 14, 20)
    cancel(other)
    move(other, 21, 22)
    cancel(other)
    cancel(mid)
    book("atlas", 12, 14)
    cancel(mid)
    book("Atlas", 0, 5)
    cancel(right)
    cancel(left)


def test_lifecycle(new_calendar):
    try:
        exercise_calendar(new_calendar())
    except Exception as error:
        raise AssertionError(error) from error


def expect_invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    raise AssertionError("Expected ValueError")


def test_invalid_intervals(new_calendar):
    try:
        cal = new_calendar()
        live = cal.book("A", -5, 5)
        dead = cal.book("B", 2, 4)
        assert cal.cancel(dead)
        for start, end in ((0, 0), (3, -3), (10, 10), (12, 10)):
            for operation, target in ((cal.book, "A"), (cal.is_free, "A"),
                                      (cal.move, live), (cal.move, dead)):
                expect_invalid(operation, target, start, end)
                assert cal.bookings("A") == [(-5, 5, live)]
                assert cal.bookings("B") == []
                assert not cal.is_free("A", 0, 1)
                assert cal.is_free("A", 5, 15)
        assert cal.cancel(live)
        assert not cal.cancel(dead)
    except Exception as error:
        raise AssertionError(error) from error
