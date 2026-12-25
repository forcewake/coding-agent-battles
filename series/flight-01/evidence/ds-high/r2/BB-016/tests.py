def checked(body):
    try:
        body()
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("unexpected exception") from exc


def expect_value_error(action):
    try:
        action()
    except ValueError:
        return
    except AssertionError:
        raise
    except Exception as exc:
        raise AssertionError("expected ValueError") from exc
    raise AssertionError("expected ValueError")


def test_fresh_calendars_are_independent(new_calendar):
    def body():
        first_cal = new_calendar()
        second_cal = new_calendar()
        assert first_cal.bookings("room") == []
        assert second_cal.bookings("room") == []
        first_key = first_cal.book("room", 0, 5)
        assert first_key is not None
        assert second_cal.is_free("room", 0, 5)
        assert second_cal.bookings("room") == []
        second_key = second_cal.book("room", 0, 5)
        assert second_key is not None
        assert first_cal.bookings("room") == [(0, 5, first_key)]
        assert second_cal.bookings("room") == [(0, 5, second_key)]
    checked(body)


def test_adjacent_bookings_are_allowed(new_calendar):
    def body():
        cal = new_calendar()
        middle = cal.book("room", 10, 20)
        after = cal.book("room", 20, 30)
        before = cal.book("room", 0, 10)
        assert middle is not None
        assert after is not None
        assert before is not None
        assert cal.bookings("room") == [
            (0, 10, before),
            (10, 20, middle),
            (20, 30, after),
        ]
        assert cal.is_free("room", -5, 0)
        assert cal.is_free("room", 30, 40)
    checked(body)


def test_overlapping_bookings_are_refused(new_calendar):
    def body():
        cal = new_calendar()
        original = cal.book("room", 10, 20)
        assert original is not None
        for start, end in [
            (10, 20),
            (5, 15),
            (15, 25),
            (12, 18),
            (5, 25),
            (10, 11),
            (19, 20),
        ]:
            assert cal.book("room", start, end) is None
        assert cal.bookings("room") == [(10, 20, original)]
    checked(body)


def test_rooms_are_independent(new_calendar):
    def body():
        cal = new_calendar()
        room_a = cal.book("alpha", 10, 20)
        room_b = cal.book("beta", 10, 20)
        assert room_a is not None
        assert room_b is not None
        assert not cal.is_free("alpha", 10, 20)
        assert not cal.is_free("beta", 10, 20)
        assert cal.is_free("gamma", 10, 20)
        assert cal.book("alpha", 15, 25) is None
        assert cal.bookings("alpha") == [(10, 20, room_a)]
        assert cal.bookings("beta") == [(10, 20, room_b)]
        next_b = cal.book("beta", 20, 30)
        assert next_b is not None
        assert cal.bookings("beta") == [(10, 20, room_b), (20, 30, next_b)]
        assert cal.bookings("alpha") == [(10, 20, room_a)]
    checked(body)


def test_bad_intervals_raise_in_book(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        expect_value_error(lambda: cal.book("room", 5, 5))
        expect_value_error(lambda: cal.book("room", 6, 5))
        expect_value_error(lambda: cal.book("room", 15, 15))
        expect_value_error(lambda: cal.book("empty", 0, 0))
        expect_value_error(lambda: cal.book("empty", 2, 1))
        assert cal.bookings("room") == [(10, 20, key)]
        assert cal.bookings("empty") == []
    checked(body)


def test_bad_intervals_raise_in_is_free(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        expect_value_error(lambda: cal.is_free("room", 5, 5))
        expect_value_error(lambda: cal.is_free("room", 6, 5))
        expect_value_error(lambda: cal.is_free("empty", 3, 3))
        expect_value_error(lambda: cal.is_free("room", 15, 15))
        expect_value_error(lambda: cal.is_free("room", 19, 10))
        assert cal.bookings("room") == [(10, 20, key)]
    checked(body)


def test_bad_intervals_raise_in_move(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 10, 20)
        second = cal.book("room", 30, 40)
        assert first is not None
        assert second is not None
        expect_value_error(lambda: cal.move(first, 5, 5))
        expect_value_error(lambda: cal.move(first, 9, 8))
        expect_value_error(lambda: cal.move(first, 15, 15))
        expect_value_error(lambda: cal.move(first, 35, 35))
        other_cal = new_calendar()
        cancelled = other_cal.book("room", 1, 2)
        assert cancelled is not None
        assert other_cal.cancel(cancelled) is True
        expect_value_error(lambda: other_cal.move(cancelled, 5, 5))
        expect_value_error(lambda: other_cal.move(cancelled, 6, 5))
        assert cal.bookings("room") == [(10, 20, first), (30, 40, second)]
        assert not cal.is_free("room", 10, 20)
        assert not cal.is_free("room", 30, 40)
        assert other_cal.bookings("room") == []
    checked(body)


def test_cancel_removes_booking(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        assert cal.cancel(key) is True
        assert cal.cancel(key) is False
        assert cal.cancel("not-a-known-key") is False
        assert cal.bookings("room") == []
        assert cal.is_free("room", 10, 20)
    checked(body)


def test_cancel_only_cancels_specified_booking(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 0, 10)
        second = cal.book("room", 20, 30)
        assert first is not None
        assert second is not None
        assert cal.cancel(first) is True
        assert cal.bookings("room") == [(20, 30, second)]
        assert cal.is_free("room", 0, 10)
        assert not cal.is_free("room", 20, 30)
        assert cal.cancel(second) is True
        assert cal.bookings("room") == []
    checked(body)


def test_identifiers_unique_and_not_reused(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 0, 5)
        second = cal.book("room", 5, 10)
        third = cal.book("other", 0, 5)
        assert first is not None
        assert second is not None
        assert third is not None
        assert len({first, second, third}) == 3
        assert cal.cancel(first) is True
        fourth = cal.book("room", 0, 5)
        assert fourth is not None
        assert len({first, second, third, fourth}) == 4
        assert fourth != first
        assert fourth != second
        assert fourth != third
    checked(body)


def test_is_free_half_open_boundaries(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        assert cal.is_free("room", 0, 10)
        assert cal.is_free("room", 20, 30)
        assert cal.is_free("room", 0, 5)
        assert not cal.is_free("room", 10, 20)
        assert not cal.is_free("room", 9, 21)
        assert not cal.is_free("room", 11, 19)
        assert not cal.is_free("room", 5, 15)
        assert not cal.is_free("room", 15, 25)
        assert cal.is_free("other", 10, 20)
    checked(body)


def test_book_after_cancel_succeeds(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 10, 20)
        assert first is not None
        assert cal.cancel(first) is True
        assert cal.is_free("room", 10, 20)
        second = cal.book("room", 10, 20)
        assert second is not None
        assert second != first
        assert not cal.is_free("room", 10, 20)
        assert cal.bookings("room") == [(10, 20, second)]
    checked(body)


def test_bookings_listed_in_start_order(new_calendar):
    def body():
        cal = new_calendar()
        late = cal.book("room", 30, 40)
        middle = cal.book("room", 20, 30)
        early = cal.book("room", 10, 20)
        other = cal.book("other", 0, 10)
        assert late is not None
        assert middle is not None
        assert early is not None
        assert other is not None
        assert cal.bookings("room") == [
            (10, 20, early),
            (20, 30, middle),
            (30, 40, late),
        ]
        assert cal.bookings("other") == [(0, 10, other)]
        assert cal.bookings("empty") == []
    checked(body)


def test_bookings_returns_new_list(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        first = cal.bookings("room")
        assert first == [(10, 20, key)]
        first.append((30, 40, "extra"))
        assert cal.bookings("room") == [(10, 20, key)]
        second = cal.bookings("room")
        second.clear()
        assert cal.bookings("room") == [(10, 20, key)]
    checked(body)


def test_move_updates_booking_and_frees_old_interval(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        assert cal.move(key, 30, 40) is True
        assert cal.bookings("room") == [(30, 40, key)]
        assert cal.is_free("room", 10, 20)
        assert not cal.is_free("room", 30, 40)
        replacement = cal.book("room", 10, 20)
        assert replacement is not None
        assert replacement != key
        assert cal.book("room", 35, 36) is None
        assert cal.bookings("room") == [
            (10, 20, replacement),
            (30, 40, key),
        ]
    checked(body)


def test_move_ignores_own_old_interval(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        assert cal.move(key, 10, 20) is True
        assert cal.bookings("room") == [(10, 20, key)]
        assert cal.move(key, 5, 15) is True
        assert cal.bookings("room") == [(5, 15, key)]
        assert cal.move(key, 0, 25) is True
        assert cal.bookings("room") == [(0, 25, key)]
        assert cal.move(key, 20, 30) is True
        assert cal.bookings("room") == [(20, 30, key)]
    checked(body)


def test_move_conflict_returns_false_and_changes_nothing(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 10, 20)
        second = cal.book("room", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.move(first, 35, 45) is False
        assert cal.move(first, 25, 35) is False
        assert cal.move(first, 15, 35) is False
        assert cal.move(second, 15, 25) is False
        assert cal.bookings("room") == [(10, 20, first), (30, 40, second)]
        assert not cal.is_free("room", 10, 20)
        assert not cal.is_free("room", 30, 40)
        assert cal.is_free("room", 20, 30)
        assert cal.is_free("room", 40, 45)
        assert cal.is_free("room", 0, 10)
    checked(body)


def test_move_adjacent_to_another_booking_allowed(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("room", 10, 20)
        second = cal.book("room", 40, 50)
        assert first is not None
        assert second is not None
        assert cal.move(first, 20, 40) is True
        assert cal.bookings("room") == [(20, 40, first), (40, 50, second)]
        assert cal.is_free("room", 10, 20)
        assert not cal.is_free("room", 20, 40)
        assert not cal.is_free("room", 40, 50)
    checked(body)


def test_move_inactive_returns_false(new_calendar):
    def body():
        cal = new_calendar()
        key = cal.book("room", 10, 20)
        assert key is not None
        assert cal.cancel(key) is True
        assert cal.move(key, 30, 40) is False
        assert cal.bookings("room") == []
        assert cal.is_free("room", 30, 40)
        assert cal.is_free("room", 10, 20)
        assert cal.move("not-a-known-key", 0, 5) is False
    checked(body)


def test_move_keeps_same_room(new_calendar):
    def body():
        cal = new_calendar()
        room_a = cal.book("alpha", 10, 20)
        room_b = cal.book("beta", 10, 20)
        assert room_a is not None
        assert room_b is not None
        assert cal.move(room_a, 30, 40) is True
        assert cal.bookings("alpha") == [(30, 40, room_a)]
        assert cal.bookings("beta") == [(10, 20, room_b)]
        assert cal.is_free("alpha", 10, 20)
        assert not cal.is_free("beta", 10, 20)
        assert cal.move(room_a, 10, 20) is True
        assert cal.bookings("alpha") == [(10, 20, room_a)]
        assert cal.bookings("beta") == [(10, 20, room_b)]
    checked(body)


def test_negative_and_large_times_are_allowed(new_calendar):
    def body():
        cal = new_calendar()
        negative = cal.book("room", -10, -5)
        huge = cal.book("room", 10**12, 10**12 + 10)
        assert negative is not None
        assert huge is not None
        assert not cal.is_free("room", -10, -5)
        assert cal.is_free("room", -5, 0)
        assert not cal.is_free("room", 10**12, 10**12 + 10)
        assert cal.bookings("room") == [
            (-10, -5, negative),
            (10**12, 10**12 + 10, huge),
        ]
        assert cal.move(negative, -20, -10) is True
        assert cal.bookings("room") == [
            (-20, -10, negative),
            (10**12, 10**12 + 10, huge),
        ]
    checked(body)
