"""Contract tests for the room booking calendar."""


def call_checked(func, *args):
    try:
        return func(*args)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("calendar method raised an unexpected exception")


def expect_value_error(func, *args):
    caught = False
    try:
        func(*args)
    except ValueError:
        caught = True
    except Exception:
        raise AssertionError("expected ValueError but got another outcome")
    assert caught


def check_listing(actual, expected):
    try:
        ok = bool(actual == expected)
    except Exception:
        ok = False
    assert ok


def contains_token(tokens, token):
    for item in tokens:
        if item == token:
            return True
    return False


def checked_book(cal, room, start, end):
    token = call_checked(cal.book, room, start, end)
    assert token is not None
    return token


def model_overlaps(active, room, start, end, skip_index):
    for i in range(len(active)):
        if i != skip_index:
            entry = active[i]
            if entry[0] == room and start < entry[2] and entry[1] < end:
                return True
    return False


def model_check(cal, rooms, active):
    for room in rooms:
        expected = []
        for entry in active:
            if entry[0] == room:
                item = (entry[1], entry[2], entry[3])
                pos = 0
                while pos < len(expected) and expected[pos][0] < item[0]:
                    pos += 1
                expected.insert(pos, item)
        check_listing(call_checked(cal.bookings, room), expected)


def next_rand(box):
    box[0] = (box[0] * 1103515245 + 12345) % 2147483648
    return (box[0] // 65536) % 1000


def run_model_sequence(new_calendar, seed, steps):
    cal = new_calendar()
    rooms = ["alpha", "beta", "gamma"]
    grid = [-20, -15, -10, -5, -2, -1, 0, 1, 2, 5, 8, 10, 12, 15, 20, 25, 30]
    box = [seed]
    active = []
    all_tokens = []

    for _ in range(steps):
        op = next_rand(box) % 10
        room = rooms[next_rand(box) % len(rooms)]
        start = grid[next_rand(box) % len(grid)]
        span_choice = next_rand(box) % 8
        if span_choice == 0:
            end = start
        elif span_choice == 1:
            end = start - (1 + next_rand(box) % 5)
        else:
            end = start + 1 + next_rand(box) % 12

        if op < 4:
            conflict = model_overlaps(active, room, start, end, -1)
            if start >= end:
                expect_value_error(cal.book, room, start, end)
            elif conflict:
                assert call_checked(cal.book, room, start, end) is None
            else:
                token = call_checked(cal.book, room, start, end)
                assert token is not None
                assert not contains_token(all_tokens, token)
                all_tokens.append(token)
                active.append([room, start, end, token])
            model_check(cal, rooms, active)
        elif op < 6:
            choice = next_rand(box) % 5
            if choice < 4 and all_tokens:
                token = all_tokens[next_rand(box) % len(all_tokens)]
            else:
                token = "@@missing@@"
            found_index = None
            for i in range(len(active)):
                if active[i][3] == token:
                    found_index = i
                    break
            result = call_checked(cal.cancel, token)
            if found_index is None:
                assert result is False
            else:
                assert result is True
                active.pop(found_index)
            model_check(cal, rooms, active)
        elif op < 9:
            choice = next_rand(box) % 5
            if choice < 4 and all_tokens:
                token = all_tokens[next_rand(box) % len(all_tokens)]
            else:
                token = "@@missing@@"
            if start >= end:
                expect_value_error(cal.move, token, start, end)
            else:
                found_index = None
                for i in range(len(active)):
                    if active[i][3] == token:
                        found_index = i
                        break
                result = call_checked(cal.move, token, start, end)
                if found_index is None:
                    assert result is False
                else:
                    target_room = active[found_index][0]
                    conflict = model_overlaps(active, target_room, start, end, found_index)
                    if conflict:
                        assert result is False
                    else:
                        assert result is True
                        active[found_index][1] = start
                        active[found_index][2] = end
            model_check(cal, rooms, active)
        else:
            if start >= end:
                expect_value_error(cal.is_free, room, start, end)
            else:
                expected_free = not model_overlaps(active, room, start, end, -1)
                assert call_checked(cal.is_free, room, start, end) is expected_free
            model_check(cal, rooms, active)


def test_half_open_boundaries(new_calendar):
    cal = new_calendar()
    b1 = checked_book(cal, "atlas", 10, 20)
    assert call_checked(cal.is_free, "atlas", 10, 20) is False
    assert call_checked(cal.is_free, "atlas", 0, 10) is True
    assert call_checked(cal.is_free, "atlas", 20, 30) is True
    assert call_checked(cal.is_free, "atlas", 0, 11) is False
    assert call_checked(cal.is_free, "atlas", 19, 30) is False
    assert call_checked(cal.is_free, "atlas", 11, 19) is False
    assert call_checked(cal.is_free, "atlas", 10, 11) is False

    left_back = checked_book(cal, "atlas", 0, 10)
    right_back = checked_book(cal, "atlas", 20, 21)
    assert left_back != b1 and right_back != b1 and left_back != right_back
    assert call_checked(cal.book, "atlas", 5, 11) is None
    assert call_checked(cal.book, "atlas", 19, 25) is None

    b_other = checked_book(cal, "beta", 10, 20)
    assert b_other != b1
    assert call_checked(cal.is_free, "beta", 9, 21) is False
    assert call_checked(cal.is_free, "beta", 20, 21) is True


def test_nested_and_contained_intervals(new_calendar):
    cal = new_calendar()
    outer = checked_book(cal, "atlas", 10, 50)
    assert call_checked(cal.book, "atlas", 20, 30) is None
    assert call_checked(cal.book, "atlas", 0, 100) is None
    assert call_checked(cal.book, "atlas", 10, 50) is None
    assert call_checked(cal.book, "atlas", 10, 11) is None
    assert call_checked(cal.book, "atlas", 49, 60) is None
    inner = checked_book(cal, "atlas", 50, 60)
    assert outer != inner
    assert call_checked(cal.is_free, "atlas", 30, 50) is False
    assert call_checked(cal.is_free, "atlas", 0, 10) is True
    check_listing(call_checked(cal.bookings, "atlas"), [(10, 50, outer), (50, 60, inner)])


def test_negative_times(new_calendar):
    cal = new_calendar()
    b1 = checked_book(cal, "atlas", -20, -10)
    b2 = checked_book(cal, "atlas", -10, 0)
    b3 = checked_book(cal, "atlas", 0, 5)
    assert call_checked(cal.is_free, "atlas", -15, -5) is False
    assert call_checked(cal.is_free, "atlas", -25, -20) is True
    assert call_checked(cal.book, "atlas", -12, -8) is None
    check_listing(call_checked(cal.bookings, "atlas"), [(-20, -10, b1), (-10, 0, b2), (0, 5, b3)])


def test_cancel_semantics_and_no_id_reuse(new_calendar):
    cal = new_calendar()
    seen = []
    first_round = []
    for room in ("a", "b", "c", "d"):
        token = checked_book(cal, room, 10, 20)
        assert not contains_token(seen, token)
        seen.append(token)
        first_round.append(token)

    assert call_checked(cal.cancel, first_round[0]) is True
    assert call_checked(cal.cancel, first_round[0]) is False
    assert call_checked(cal.cancel, "@@missing@@") is False
    assert call_checked(cal.is_free, "a", 10, 20) is True

    replacement = checked_book(cal, "a", 10, 20)
    assert not contains_token(seen, replacement)
    seen.append(replacement)

    for token in first_round[1:]:
        assert call_checked(cal.cancel, token) is True
    for room in ("b", "c", "d"):
        assert call_checked(cal.is_free, room, 10, 20) is True
        token = checked_book(cal, room, 10, 20)
        assert not contains_token(seen, token)
        seen.append(token)

    check_listing(call_checked(cal.bookings, "a"), [(10, 20, replacement)])


def test_bookings_order_shape_and_rooms(new_calendar):
    cal = new_calendar()
    t1 = checked_book(cal, "r1", 50, 60)
    t2 = checked_book(cal, "r1", 10, 20)
    t3 = checked_book(cal, "r1", 30, 40)
    t4 = checked_book(cal, "r1", 0, 5)
    other = checked_book(cal, "r2", 20, 30)

    check_listing(
        call_checked(cal.bookings, "r1"),
        [(0, 5, t4), (10, 20, t2), (30, 40, t3), (50, 60, t1)],
    )
    check_listing(call_checked(cal.bookings, "r2"), [(20, 30, other)])
    check_listing(call_checked(cal.bookings, "empty"), [])

    assert call_checked(cal.cancel, t3) is True
    check_listing(
        call_checked(cal.bookings, "r1"),
        [(0, 5, t4), (10, 20, t2), (50, 60, t1)],
    )


def test_bookings_returns_new_list(new_calendar):
    cal = new_calendar()
    a = checked_book(cal, "r", 10, 20)
    b = checked_book(cal, "r", 30, 40)
    snap = call_checked(cal.bookings, "r")
    check_listing(snap, [(10, 20, a), (30, 40, b)])
    try:
        snap.append((50, 60, "extra"))
        snap.pop(0)
    except Exception:
        raise AssertionError("bookings must return a mutable list")
    check_listing(call_checked(cal.bookings, "r"), [(10, 20, a), (30, 40, b)])


def test_move_basic_and_room_preservation(new_calendar):
    cal = new_calendar()
    a = checked_book(cal, "r1", 10, 20)
    b = checked_book(cal, "r2", 10, 20)
    c = checked_book(cal, "r1", 40, 50)

    assert call_checked(cal.move, a, 20, 30) is True
    check_listing(call_checked(cal.bookings, "r1"), [(20, 30, a), (40, 50, c)])
    check_listing(call_checked(cal.bookings, "r2"), [(10, 20, b)])

    assert call_checked(cal.move, a, 40, 50) is False
    assert call_checked(cal.move, a, 35, 45) is False
    assert call_checked(cal.move, a, 0, 100) is False
    assert call_checked(cal.move, a, 39, 50) is False
    check_listing(call_checked(cal.bookings, "r1"), [(20, 30, a), (40, 50, c)])

    assert call_checked(cal.move, a, 50, 60) is True
    check_listing(call_checked(cal.bookings, "r1"), [(40, 50, c), (50, 60, a)])
    check_listing(call_checked(cal.bookings, "r2"), [(10, 20, b)])

    assert call_checked(cal.cancel, a) is True
    assert call_checked(cal.move, a, 60, 70) is False
    assert call_checked(cal.move, "@@missing@@", 60, 70) is False
    check_listing(call_checked(cal.bookings, "r1"), [(40, 50, c)])
    assert call_checked(cal.is_free, "r1", 60, 70) is True


def test_move_never_conflicts_with_itself(new_calendar):
    cal = new_calendar()
    a = checked_book(cal, "atlas", 10, 20)
    assert call_checked(cal.move, a, 12, 22) is True
    check_listing(call_checked(cal.bookings, "atlas"), [(12, 22, a)])
    assert call_checked(cal.move, a, 12, 22) is True
    assert call_checked(cal.move, a, 5, 30) is True
    check_listing(call_checked(cal.bookings, "atlas"), [(5, 30, a)])
    assert call_checked(cal.is_free, "atlas", 0, 5) is True
    assert call_checked(cal.is_free, "atlas", 30, 35) is True
    assert call_checked(cal.is_free, "atlas", 5, 6) is False


def test_move_keeps_identifier_and_room(new_calendar):
    cal = new_calendar()
    a = checked_book(cal, "x", 0, 10)
    b = checked_book(cal, "x", 20, 30)
    c = checked_book(cal, "y", 0, 10)
    assert call_checked(cal.move, a, 20, 30) is False
    assert call_checked(cal.move, a, 30, 40) is True
    check_listing(call_checked(cal.bookings, "x"), [(20, 30, b), (30, 40, a)])
    check_listing(call_checked(cal.bookings, "y"), [(0, 10, c)])
    assert call_checked(cal.move, a, 5, 25) is False
    check_listing(call_checked(cal.bookings, "x"), [(20, 30, b), (30, 40, a)])


def test_value_error_precedence_and_no_mutation(new_calendar):
    cal = new_calendar()
    a = checked_book(cal, "atlas", 10, 20)
    b = checked_book(cal, "atlas", 30, 40)
    assert call_checked(cal.cancel, b) is True
    expected = [(10, 20, a)]

    for start, end in ((5, 5), (6, 5), (0, -1), (-3, -3), (12, 10), (35, 30)):
        expect_value_error(cal.book, "atlas", start, end)
        expect_value_error(cal.is_free, "atlas", start, end)
        expect_value_error(cal.move, a, start, end)
        expect_value_error(cal.move, b, start, end)
        expect_value_error(cal.move, "@@missing@@", start, end)
        check_listing(call_checked(cal.bookings, "atlas"), expected)

    assert call_checked(cal.is_free, "atlas", 30, 40) is True
    assert call_checked(cal.is_free, "atlas", 10, 20) is False
    fresh = checked_book(cal, "atlas", 30, 40)
    assert fresh != b
    check_listing(call_checked(cal.bookings, "atlas"), [(10, 20, a), (30, 40, fresh)])


def test_model_sequences(new_calendar):
    for seed in (3, 17, 42, 101, 277, 619, 1237, 4093):
        run_model_sequence(new_calendar, seed, 350)
