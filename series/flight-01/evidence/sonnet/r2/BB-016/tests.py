"""Contract tests for the booking calendar."""


def raises_value_error(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    return False


def room_name(text):
    # An equal string that is not the same object.
    return "".join(list(text))


def must_book(cal, room, start, end):
    key = cal.book(room, start, end)
    assert key is not None
    return key


def test_empty_calendar(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 1) == True


def test_calendars_are_independent(new_calendar):
    first = new_calendar()
    second = new_calendar()
    must_book(first, "atlas", 10, 20)
    assert second.bookings("atlas") == []
    assert second.is_free("atlas", 10, 20) == True
    must_book(second, "atlas", 10, 20)
    third = new_calendar()
    assert third.bookings("atlas") == []


def test_overlap_matrix(new_calendar):
    for start in range(5, 26):
        for end in range(start + 1, 27):
            cal = new_calendar()
            key = must_book(cal, "atlas", 10, 20)
            free = end <= 10 or start >= 20
            assert cal.is_free("atlas", start, end) == free
            other = cal.book("atlas", start, end)
            if free:
                assert other is not None and other != key
                assert cal.bookings("atlas") == sorted(
                    [(10, 20, key), (start, end, other)], key=lambda row: row[0])
            else:
                assert other is None
                assert cal.bookings("atlas") == [(10, 20, key)]


def test_move_matrix_against_other_booking(new_calendar):
    for start in range(0, 26):
        for end in range(start + 1, 27):
            cal = new_calendar()
            fixed = must_book(cal, "atlas", 10, 15)
            key = must_book(cal, "atlas", 30, 35)
            free = end <= 10 or start >= 15
            assert cal.move(key, start, end) == free
            if free:
                expected = sorted([(10, 15, fixed), (start, end, key)], key=lambda row: row[0])
            else:
                expected = [(10, 15, fixed), (30, 35, key)]
            assert cal.bookings("atlas") == expected


def test_move_never_conflicts_with_itself(new_calendar):
    for start, end in [(10, 20), (11, 19), (9, 21), (5, 11), (19, 25), (10, 11),
                       (19, 20), (20, 30), (0, 10)]:
        cal = new_calendar()
        key = must_book(cal, "atlas", 10, 20)
        assert cal.move(key, start, end) == True
        assert cal.bookings("atlas") == [(start, end, key)]
        assert cal.is_free("atlas", start, end) == False
        assert cal.book("atlas", start, end) is None


def test_move_frees_old_slot_and_takes_new_one(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 10, 20)
    assert cal.move(key, 40, 50) == True
    assert cal.is_free("atlas", 10, 20) == True
    assert cal.is_free("atlas", 40, 50) == False
    other = must_book(cal, "atlas", 10, 20)
    assert other != key
    assert cal.book("atlas", 45, 46) is None
    assert cal.move(key, 60, 70) == True
    assert cal.bookings("atlas") == [(10, 20, other), (60, 70, key)]
    assert cal.cancel(key) == True
    assert cal.bookings("atlas") == [(10, 20, other)]
    assert cal.is_free("atlas", 40, 70) == True


def test_move_keeps_room_and_ignores_other_rooms(new_calendar):
    cal = new_calendar()
    atlas = must_book(cal, "atlas", 10, 20)
    zeus = must_book(cal, "zeus", 30, 40)
    assert cal.move(zeus, 10, 20) == True
    assert cal.bookings("atlas") == [(10, 20, atlas)]
    assert cal.bookings("zeus") == [(10, 20, zeus)]
    assert cal.move(atlas, 30, 40) == True
    assert cal.bookings("atlas") == [(30, 40, atlas)]
    assert cal.bookings("zeus") == [(10, 20, zeus)]


def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    first = must_book(cal, "atlas", 10, 20)
    second = must_book(cal, "atlas", 30, 40)
    assert cal.move(first, 35, 45) == False
    assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]
    assert cal.is_free("atlas", 10, 20) == False
    assert cal.is_free("atlas", 40, 45) == True
    assert cal.book("atlas", 10, 20) is None
    assert cal.cancel(first) == True
    assert cal.bookings("atlas") == [(30, 40, second)]


def test_cancel(new_calendar):
    cal = new_calendar()
    first = must_book(cal, "atlas", 10, 20)
    second = must_book(cal, "atlas", 20, 30)
    third = must_book(cal, "zeus", 10, 20)
    assert cal.cancel(second) == True
    assert cal.cancel(second) == False
    assert cal.bookings("atlas") == [(10, 20, first)]
    assert cal.bookings("zeus") == [(10, 20, third)]
    assert cal.is_free("atlas", 20, 30) == True
    assert cal.cancel(first) == True
    assert cal.cancel(third) == True
    assert cal.bookings("atlas") == []
    assert cal.bookings("zeus") == []
    assert cal.is_free("atlas", 0, 100) == True
    assert cal.cancel(first) == False


def test_first_booking_can_be_managed(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 1, 2)
    assert cal.move(key, 3, 4) == True
    assert cal.cancel(key) == True
    assert cal.bookings("atlas") == []


def test_inactive_ids_cannot_be_moved_or_cancelled(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 10, 20)
    assert cal.cancel(key) == True
    assert cal.move(key, 30, 40) == False
    assert cal.move(key, 10, 20) == False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 100) == True
    assert cal.cancel(key) == False
    foreign = must_book(new_calendar(), "atlas", 1, 2)
    empty = new_calendar()
    assert empty.cancel(foreign) == False
    assert empty.move(foreign, 5, 6) == False
    assert empty.bookings("atlas") == []


def test_invalid_intervals_raise_first(new_calendar):
    cal = new_calendar()
    for start, end in [(5, 5), (6, 5), (0, 0), (-1, -2), (100, 0)]:
        assert raises_value_error(cal.book, "atlas", start, end)
        assert raises_value_error(cal.is_free, "atlas", start, end)
    assert cal.bookings("atlas") == []
    key = must_book(cal, "atlas", 10, 20)
    gone = must_book(cal, "atlas", 30, 40)
    assert cal.cancel(gone) == True
    for start, end in [(15, 15), (18, 12), (10, 10), (20, 20), (25, 25), (50, 40), (30, 5)]:
        assert raises_value_error(cal.book, "atlas", start, end)
        assert raises_value_error(cal.book, "new room", start, end)
        assert raises_value_error(cal.is_free, "atlas", start, end)
        assert raises_value_error(cal.is_free, "new room", start, end)
        assert raises_value_error(cal.move, key, start, end)
        assert raises_value_error(cal.move, gone, start, end)
        assert cal.bookings("atlas") == [(10, 20, key)]
        assert cal.bookings("new room") == []


def test_rooms_are_exact_strings(new_calendar):
    cal = new_calendar()
    names = ["atlas", "Atlas", "ATLAS", "atlas ", " atlas", "atla", "atlas2", "", " ",
             "a:b", "a", "b", "meeting room number one with a long name",
             "meeting room number one with a long nam3"]
    keys = {}
    for name in names:
        keys[name] = must_book(cal, name, 10, 20)
    assert len(set(keys.values())) == len(names)
    for name in names:
        assert cal.bookings(room_name(name)) == [(10, 20, keys[name])]
        assert cal.is_free(room_name(name), 10, 20) == False
        assert cal.book(room_name(name), 10, 20) is None


def test_unusual_times(new_calendar):
    cal = new_calendar()
    big = 10 ** 18
    spans = [(-big, -big + 1), (-20, -10), (-10, 0), (0, 1), (1, 9), (9, 10), (10, 100),
             (100, 101), (big, big + 1), (big + 1, big + 2)]
    keys = {}
    for start, end in reversed(spans):
        keys[start] = must_book(cal, "atlas", start, end)
    assert cal.bookings("atlas") == [(s, e, keys[s]) for s, e in spans]
    for start, end in spans:
        assert cal.is_free("atlas", int(str(start)), int(str(end))) == False
    assert cal.is_free("atlas", -10 ** 6, -20) == True
    assert cal.is_free("atlas", 101, big) == True
    long = new_calendar()
    key = must_book(long, "atlas", -big, big)
    assert long.book("atlas", 0, 1) is None
    assert long.is_free("atlas", big - 1, big) == False
    assert long.move(key, int(str(big)), int(str(big + 5))) == True
    must_book(long, "atlas", int(str(big + 5)), big + 6)


def test_bookings_returns_sorted_fresh_list(new_calendar):
    cal = new_calendar()
    c = must_book(cal, "atlas", 100, 110)
    a = must_book(cal, "atlas", 9, 10)
    b = must_book(cal, "atlas", 20, 90)
    expected = [(9, 10, a), (20, 90, b), (100, 110, c)]
    seen = cal.bookings("atlas")
    assert seen == expected
    seen.reverse()
    seen.pop()
    seen.append((0, 1, a))
    assert cal.bookings("atlas") == expected
    first = cal.bookings("atlas")
    second = cal.bookings("atlas")
    assert first is not second
    none = cal.bookings("zeus")
    none.append((1, 2, a))
    assert cal.bookings("zeus") == []
    assert cal.move(a, 200, 210) == True
    assert first == expected
    assert cal.bookings("atlas") == [(20, 90, b), (100, 110, c), (200, 210, a)]


def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()
    old = []
    for round_number in range(150):
        first = must_book(cal, "atlas", 10, 20)
        second = must_book(cal, "atlas", 30, 40)
        for key in (first, second):
            assert key not in seen
            seen.add(key)
        assert cal.move(first, 50, 60) == True
        assert cal.book("atlas", 50, 60) is None
        third = must_book(cal, "zeus", 10, 20)
        assert third not in seen
        seen.add(third)
        if round_number % 2:
            assert cal.cancel(first) == True
            assert cal.cancel(second) == True
        else:
            assert cal.cancel(second) == True
            assert cal.cancel(first) == True
        assert cal.cancel(third) == True
        old.append(first)
    keeper = must_book(cal, "atlas", 1, 2)
    for key in old:
        assert cal.cancel(key) == False
    assert cal.bookings("atlas") == [(1, 2, keeper)]


def test_many_bookings(new_calendar):
    cal = new_calendar()
    keys = []
    for index in range(300):
        keys.append(must_book(cal, "atlas", index * 2, index * 2 + 2))
    assert len(set(keys)) == 300
    assert cal.bookings("atlas") == [(i * 2, i * 2 + 2, keys[i]) for i in range(300)]
    for index in range(300):
        assert cal.is_free("atlas", index * 2, index * 2 + 1) == False
    for index in range(0, 300, 2):
        assert cal.cancel(keys[index]) == True
    assert cal.bookings("atlas") == [(i * 2, i * 2 + 2, keys[i]) for i in range(1, 300, 2)]


def test_random_operations_match_model(new_calendar):
    for seed in range(40):
        state = [seed * 7919 + 17]

        def pick(limit):
            state[0] = (state[0] * 1103515245 + 12345) % (2 ** 31)
            return (state[0] >> 16) % limit

        cal = new_calendar()
        active = {}
        issued = []
        rooms = ["atlas", "zeus", "Atlas"]

        def free(room, start, end, ignore):
            for key, (r, s, e) in active.items():
                if key != ignore and r == room and start < e and s < end:
                    return False
            return True

        for _ in range(120):
            action = pick(5)
            room = rooms[pick(3)]
            start = pick(30)
            end = start + 1 + pick(8)
            if action <= 1:
                expected = free(room, start, end, None)
                key = cal.book(room_name(room), start, end)
                if expected:
                    assert key is not None and key not in issued
                    issued.append(key)
                    active[key] = (room, start, end)
                else:
                    assert key is None
            elif action == 2 and issued:
                key = issued[pick(len(issued))]
                assert cal.cancel(key) == (key in active)
                active.pop(key, None)
            elif action == 3 and issued:
                key = issued[pick(len(issued))]
                expected = key in active and free(active[key][0], start, end, key)
                assert cal.move(key, start, end) == expected
                if expected:
                    active[key] = (active[key][0], start, end)
            else:
                assert cal.is_free(room, start, end) == free(room, start, end, None)
            for name in rooms:
                rows = [(s, e, k) for k, (r, s, e) in active.items() if r == name]
                rows.sort(key=lambda row: row[0])
                assert cal.bookings(name) == rows
