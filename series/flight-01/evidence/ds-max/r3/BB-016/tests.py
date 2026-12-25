"""Behavioural tests for the booking calendar contract."""


def guard(body):
    try:
        body()
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def raises_value_error(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


def test_empty_calendar_is_free(new_calendar):
    def body():
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        assert cal.bookings("other-room") == []
        assert cal.is_free("atlas", 0, 10)
        assert cal.is_free("atlas", -5, 0)
    guard(body)


def test_book_half_open_intervals_and_boundaries(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        assert not cal.is_free("atlas", 10, 20)
        assert not cal.is_free("atlas", 12, 18)
        assert not cal.is_free("atlas", 5, 15)
        assert not cal.is_free("atlas", 15, 25)
        assert not cal.is_free("atlas", 5, 25)
        assert cal.is_free("atlas", 0, 10)
        assert cal.is_free("atlas", 20, 30)
        second = cal.book("atlas", 20, 30)
        assert second is not None
        third = cal.book("atlas", 0, 10)
        assert third is not None
        assert cal.book("atlas", 12, 18) is None
        assert cal.book("atlas", 5, 15) is None
        assert cal.book("atlas", 15, 25) is None
        assert cal.book("atlas", 5, 25) is None
        assert cal.book("atlas", 10, 20) is None
        assert cal.bookings("atlas") == [
            (0, 10, third),
            (10, 20, first),
            (20, 30, second),
        ]
    guard(body)


def test_rooms_do_not_interfere(new_calendar):
    def body():
        cal = new_calendar()
        left = cal.book("alpha", 10, 20)
        right = cal.book("beta", 10, 20)
        assert left is not None
        assert right is not None
        assert left != right
        assert not cal.is_free("alpha", 10, 20)
        assert not cal.is_free("beta", 10, 20)
        assert cal.cancel(left) is True
        assert cal.is_free("alpha", 10, 20)
        assert not cal.is_free("beta", 10, 20)
        assert cal.bookings("alpha") == []
        assert cal.bookings("beta") == [(10, 20, right)]
        new_left = cal.book("alpha", 10, 20)
        assert new_left is not None
        assert new_left != left
        assert new_left != right
    guard(body)


def test_failed_booking_changes_nothing(new_calendar):
    def body():
        cal = new_calendar()
        token = cal.book("atlas", 10, 20)
        assert token is not None
        before = cal.bookings("atlas")
        assert cal.book("atlas", 10, 11) is None
        assert cal.book("atlas", 19, 21) is None
        assert cal.book("atlas", 11, 19) is None
        assert cal.book("atlas", 10, 20) is None
        assert cal.bookings("atlas") == before
        assert not cal.is_free("atlas", 10, 20)
        assert cal.book("atlas", 0, 10) is not None
    guard(body)


def test_cancel_active_inactive_and_frees_interval(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("atlas", 0, 10)
        second = cal.book("atlas", 20, 30)
        assert first is not None
        assert second is not None
        assert cal.cancel(first) is True
        assert cal.cancel(first) is False
        assert cal.is_free("atlas", 0, 10)
        assert not cal.is_free("atlas", 20, 30)
        assert cal.bookings("atlas") == [(20, 30, second)]
        replacement = cal.book("atlas", 0, 10)
        assert replacement is not None
        assert replacement != first
        assert cal.bookings("atlas") == [(0, 10, replacement), (20, 30, second)]
        assert cal.cancel(second) is True
        assert cal.cancel(second) is False
        assert cal.is_free("atlas", 20, 30)
        assert cal.bookings("atlas") == [(0, 10, replacement)]
    guard(body)


def test_tokens_are_unique_and_never_reused(new_calendar):
    def body():
        cal = new_calendar()
        seen = set()
        first = cal.book("north", 0, 10)
        assert first is not None
        assert first not in seen
        seen.add(first)
        second = cal.book("south", 0, 10)
        assert second is not None
        assert second not in seen
        seen.add(second)
        third = cal.book("north", 20, 30)
        assert third is not None
        assert third not in seen
        seen.add(third)
        assert cal.cancel(second) is True
        fourth = cal.book("south", 0, 10)
        assert fourth is not None
        assert fourth not in seen
        seen.add(fourth)
        assert cal.cancel(first) is True
        assert cal.cancel(third) is True
        assert cal.cancel(fourth) is True
        assert cal.bookings("north") == []
        assert cal.bookings("south") == []
        fifth = cal.book("north", 0, 10)
        assert fifth is not None
        assert fifth not in seen
        seen.add(fifth)
    guard(body)


def test_move_basic_keeps_token_and_frees_old_interval(new_calendar):
    def body():
        cal = new_calendar()
        token = cal.book("atlas", 0, 10)
        assert token is not None
        assert cal.move(token, 20, 30) is True
        assert cal.bookings("atlas") == [(20, 30, token)]
        assert cal.is_free("atlas", 0, 10)
        assert not cal.is_free("atlas", 20, 30)
        replacement = cal.book("atlas", 0, 10)
        assert replacement is not None
        assert replacement != token
        assert cal.bookings("atlas") == [(0, 10, replacement), (20, 30, token)]
        assert cal.cancel(token) is True
        assert cal.is_free("atlas", 20, 30)
    guard(body)


def test_move_does_not_conflict_with_itself(new_calendar):
    def body():
        cal = new_calendar()
        token = cal.book("atlas", 10, 20)
        assert token is not None
        assert cal.move(token, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, token)]
        assert cal.move(token, 12, 18) is True
        assert cal.bookings("atlas") == [(12, 18, token)]
        assert cal.move(token, 5, 25) is True
        assert cal.bookings("atlas") == [(5, 25, token)]
        assert cal.is_free("atlas", 0, 5)
        assert not cal.is_free("atlas", 5, 25)
    guard(body)


def test_move_rejects_conflicts_without_changing_state(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        before = cal.bookings("atlas")
        assert cal.move(first, 35, 45) is False
        assert cal.move(first, 25, 35) is False
        assert cal.move(first, 32, 38) is False
        assert cal.move(first, 25, 45) is False
        assert cal.move(first, 30, 40) is False
        assert cal.move(second, 5, 15) is False
        assert cal.bookings("atlas") == before
        assert not cal.is_free("atlas", 10, 20)
        assert not cal.is_free("atlas", 30, 40)
        assert cal.move(first, 20, 30) is True
        assert cal.bookings("atlas") == [(20, 30, first), (30, 40, second)]
        assert cal.is_free("atlas", 10, 20)
    guard(body)


def test_move_inactive_returns_false_and_changes_nothing(new_calendar):
    def body():
        cal = new_calendar()
        first = cal.book("atlas", 0, 10)
        active = cal.book("atlas", 20, 30)
        assert first is not None
        assert active is not None
        assert cal.cancel(first) is True
        assert cal.move(first, 40, 50) is False
        assert cal.move(first, 25, 35) is False
        assert cal.move(first, 20, 30) is False
        assert cal.bookings("atlas") == [(20, 30, active)]
        assert cal.is_free("atlas", 0, 10)
        assert cal.is_free("atlas", 40, 50)
        assert not cal.is_free("atlas", 20, 30)
    guard(body)


def test_move_only_checks_bookings_in_same_room(new_calendar):
    def body():
        cal = new_calendar()
        alpha = cal.book("alpha", 0, 10)
        beta = cal.book("beta", 0, 10)
        assert alpha is not None
        assert beta is not None
        assert cal.move(alpha, 0, 5) is True
        assert cal.bookings("alpha") == [(0, 5, alpha)]
        assert cal.bookings("beta") == [(0, 10, beta)]
        assert cal.move(beta, 0, 5) is True
        assert cal.bookings("beta") == [(0, 5, beta)]
        assert not cal.is_free("alpha", 0, 5)
        assert not cal.is_free("beta", 0, 5)
    guard(body)


def test_is_free_overlap_cases(new_calendar):
    def body():
        cal = new_calendar()
        token = cal.book("atlas", 10, 20)
        assert token is not None
        assert not cal.is_free("atlas", 10, 20)
        assert not cal.is_free("atlas", 12, 18)
        assert not cal.is_free("atlas", 5, 15)
        assert not cal.is_free("atlas", 15, 25)
        assert not cal.is_free("atlas", 0, 30)
        assert cal.is_free("atlas", 9, 10)
        assert cal.is_free("atlas", 20, 21)
        assert cal.is_free("beta", 10, 20)
        assert cal.cancel(token) is True
        assert cal.is_free("atlas", 10, 20)
    guard(body)


def test_invalid_intervals_raise_first_and_change_nothing(new_calendar):
    def body():
        cal = new_calendar()
        raises_value_error(cal.book, "atlas", 5, 5)
        raises_value_error(cal.book, "atlas", 6, 5)
        raises_value_error(cal.is_free, "atlas", 5, 5)
        raises_value_error(cal.is_free, "atlas", 6, 5)
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 0, 10)

        existing = cal.book("atlas", 10, 20)
        assert existing is not None
        before = cal.bookings("atlas")
        raises_value_error(cal.book, "atlas", 10, 10)
        raises_value_error(cal.book, "atlas", 15, 15)
        raises_value_error(cal.book, "atlas", 15, 12)
        raises_value_error(cal.book, "atlas", 20, 20)
        raises_value_error(cal.move, existing, 10, 10)
        raises_value_error(cal.move, existing, 12, 12)
        raises_value_error(cal.move, existing, 20, 10)
        raises_value_error(cal.is_free, "atlas", 10, 10)
        raises_value_error(cal.is_free, "atlas", 15, 15)
        raises_value_error(cal.is_free, "atlas", 20, 10)
        assert cal.bookings("atlas") == before
        assert not cal.is_free("atlas", 10, 20)
        assert not cal.is_free("atlas", 12, 18)

        temporary = cal.book("other", 0, 5)
        assert temporary is not None
        assert cal.cancel(temporary) is True
        raises_value_error(cal.move, temporary, 5, 5)
        raises_value_error(cal.move, temporary, 7, 6)
        assert cal.bookings("other") == []
        assert cal.move(existing, 30, 40) is True
        assert cal.bookings("atlas") == [(30, 40, existing)]
    guard(body)


def test_bookings_are_sorted_filtered_and_fresh_lists(new_calendar):
    def body():
        cal = new_calendar()
        assert cal.bookings("atlas") == []
        late = cal.book("atlas", 100, 120)
        early = cal.book("atlas", -20, -10)
        middle = cal.book("atlas", 30, 40)
        other = cal.book("beta", 0, 5)
        assert late is not None
        assert early is not None
        assert middle is not None
        assert other is not None
        expected = [(-20, -10, early), (30, 40, middle), (100, 120, late)]
        listed = cal.bookings("atlas")
        assert listed == expected
        assert cal.bookings("beta") == [(0, 5, other)]
        second = cal.bookings("atlas")
        assert second == expected
        assert listed is not second
        listed.clear()
        assert cal.bookings("atlas") == expected
        assert cal.cancel(early) is True
        assert cal.move(late, 0, 10) is True
        assert cal.bookings("atlas") == [(0, 10, late), (30, 40, middle)]
        assert cal.bookings("beta") == [(0, 5, other)]
    guard(body)


def test_negative_and_large_integer_times(new_calendar):
    def body():
        cal = new_calendar()
        low = cal.book("atlas", -10 ** 18, -10 ** 18 + 5)
        high = cal.book("atlas", 10 ** 18, 10 ** 18 + 5)
        assert low is not None
        assert high is not None
        assert not cal.is_free("atlas", -10 ** 18 + 1, -10 ** 18 + 2)
        assert cal.is_free("atlas", -10 ** 18 + 5, 10 ** 18)
        assert cal.bookings("atlas") == [
            (-10 ** 18, -10 ** 18 + 5, low),
            (10 ** 18, 10 ** 18 + 5, high),
        ]
        assert cal.move(low, 0, 1) is True
        assert cal.bookings("atlas") == [
            (0, 1, low),
            (10 ** 18, 10 ** 18 + 5, high),
        ]
    guard(body)
