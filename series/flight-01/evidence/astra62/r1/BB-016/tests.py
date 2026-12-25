"""Public contract tests for the booking calendar."""


def overlaps(start, end, other_start, other_end):
    return start < other_end and other_start < end


def check_state(cal, rooms):
    for room, expected in rooms.items():
        assert cal.bookings(room) == sorted(expected)
        for start in range(-4, 8):
            for end in range(start + 1, 9):
                free = all(not overlaps(start, end, a, b) for a, b, key in expected)
                assert cal.is_free(room, start, end) is free


def exercise_calendar(cal):
    rooms = {"A": [], "B": [], "unused": []}
    issued = set()

    def book(room, start, end):
        expected = rooms[room]
        free = all(not overlaps(start, end, a, b) for a, b, key in expected)
        key = cal.book(room, start, end)
        if free:
            assert key is not None and key not in issued
            issued.add(key)
            expected.append((start, end, key))
        else:
            assert key is None
        check_state(cal, rooms)
        return key

    def move(room, key, start, end):
        expected = rooms[room]
        active = any(other == key for a, b, other in expected)
        free = all(other == key or not overlaps(start, end, a, b)
                   for a, b, other in expected)
        assert cal.move(key, start, end) is (active and free)
        if active and free:
            rooms[room] = [row for row in expected if row[2] != key]
            rooms[room].append((start, end, key))
        check_state(cal, rooms)

    def cancel(room, key):
        expected = rooms[room]
        active = any(other == key for a, b, other in expected)
        assert cal.cancel(key) is active
        rooms[room] = [row for row in expected if row[2] != key]
        check_state(cal, rooms)

    check_state(cal, rooms)
    first = book("A", 2, 5)
    twin = book("B", 2, 5)
    for start, end in [(2, 5), (3, 4), (1, 6), (0, 3), (4, 7), (2, 4), (3, 5)]:
        book("A", start, end)
    left = book("A", -2, 2)
    right = book("A", 5, 7)
    for start, end in [(2, 5), (3, 4), (2, 4), (1, 3), (4, 6), (-3, 8), (2, 5)]:
        move("A", first, start, end)
    move("A", right, -4, -2)
    move("A", left, 5, 7)
    cancel("A", first)
    cancel("A", first)
    move("A", first, 2, 5)
    replacement = book("A", 2, 5)
    cancel("A", first)
    cancel("B", twin)
    cancel("A", left)
    cancel("A", right)
    cancel("A", replacement)
    book("A", 2, 5)


def test_lifecycle(new_calendar):
    try:
        exercise_calendar(new_calendar())
    except Exception as error:
        raise AssertionError("Calendar lifecycle failed") from error


def expect_invalid(action, args):
    try:
        action(*args)
    except ValueError:
        return
    raise AssertionError("Invalid interval accepted")


def test_validation(new_calendar):
    try:
        cal = new_calendar()
        dead = cal.book("B", -1, 1)
        assert dead is not None and cal.cancel(dead) is True
        live = cal.book("A", 0, 5)
        assert live is not None and live != dead
        rooms = {"A": [(0, 5, live)], "B": []}
        for start, end in [(2, 2), (3, 1), (-2, -3)]:
            for action, target in [(cal.book, "A"), (cal.is_free, "A"),
                                   (cal.move, live), (cal.move, dead)]:
                expect_invalid(action, (target, start, end))
                check_state(cal, rooms)
    except Exception as error:
        raise AssertionError("Interval validation failed") from error


def test_booking_lists_are_independent(new_calendar):
    try:
        cal = new_calendar()
        old = cal.bookings("A")
        key = cal.book("A", -2, 3)
        assert old == [] and key is not None
        snapshot = cal.bookings("A")
        duplicate = cal.bookings("A")
        assert snapshot is not duplicate
        snapshot.clear()
        assert duplicate == [(-2, 3, key)] and cal.bookings("A") == duplicate
        assert cal.move(key, 1, 4) is True
        assert duplicate == [(-2, 3, key)]
        assert cal.bookings("A") == [(1, 4, key)]
    except Exception as error:
        raise AssertionError("Booking list snapshot failed") from error
