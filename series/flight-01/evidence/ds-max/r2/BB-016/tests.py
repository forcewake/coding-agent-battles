"""Behavioral tests for the room booking calendar contract."""


def expect_book_value_error(cal, room, start, end):
    try:
        cal.book(room, start, end)
    except ValueError:
        return
    except Exception:
        raise AssertionError
    raise AssertionError


def expect_move_value_error(cal, ref, start, end):
    try:
        cal.move(ref, start, end)
    except ValueError:
        return
    except Exception:
        raise AssertionError
    raise AssertionError


def expect_is_free_value_error(cal, room, start, end):
    try:
        cal.is_free(room, start, end)
    except ValueError:
        return
    except Exception:
        raise AssertionError
    raise AssertionError


def test_book_returns_usable_reference(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 9, 10)
        assert first is not None
        seen = set()
        seen.add(first)
        assert first in seen
        assert cal.cancel(first) is True
        assert cal.cancel(first) is False
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_adjacent_bookings_are_allowed(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 9, 10)
        second = cal.book("atlas", 10, 11)
        assert first is not None
        assert second is not None
        assert first != second
        third = cal.book("atlas", 8, 9)
        assert third is not None
        assert cal.bookings("atlas") == [
            (8, 9, third),
            (9, 10, first),
            (10, 11, second),
        ]
        assert cal.is_free("atlas", 11, 12) is True
        assert cal.is_free("atlas", 10, 11) is False
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_book_rejects_all_overlap_shapes(new_calendar):
    try:
        cal = new_calendar()
        original = cal.book("atlas", 10, 20)
        assert original is not None
        attempted = [
            (12, 18),
            (5, 15),
            (15, 25),
            (0, 30),
            (10, 20),
            (10, 11),
            (19, 21),
            (9, 11),
        ]
        for start, end in attempted:
            assert cal.book("atlas", start, end) is None
        assert cal.bookings("atlas") == [(10, 20, original)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_book_allows_separate_intervals_and_rooms(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        before = cal.book("atlas", 0, 10)
        after = cal.book("atlas", 20, 30)
        other = cal.book("zulu", 10, 20)
        assert before is not None
        assert after is not None
        assert other is not None
        assert cal.bookings("atlas") == [
            (0, 10, before),
            (10, 20, first),
            (20, 30, after),
        ]
        assert cal.bookings("zulu") == [(10, 20, other)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_failed_book_creates_nothing(new_calendar):
    try:
        cal = new_calendar()
        original = cal.book("atlas", 10, 20)
        assert original is not None
        assert cal.book("atlas", 15, 25) is None
        assert cal.cancel(original) is True
        assert cal.is_free("atlas", 15, 25) is True
        assert cal.bookings("atlas") == []
        replacement = cal.book("atlas", 15, 25)
        assert replacement is not None
        assert replacement != original
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_cancel_returns_and_effects(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.cancel(first) is True
        assert cal.cancel(first) is False
        assert cal.cancel(None) is False
        assert cal.bookings("atlas") == [(30, 40, second)]
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("atlas", 30, 40) is False
        assert cal.cancel(second) is True
        assert cal.cancel(second) is False
        assert cal.bookings("atlas") == []
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_cancel_unknown_from_empty_calendar(new_calendar):
    try:
        first_cal = new_calendar()
        second_cal = new_calendar()
        ref = first_cal.book("atlas", 1, 2)
        assert ref is not None
        assert second_cal.cancel(ref) is False
        assert second_cal.bookings("atlas") == []
        assert first_cal.bookings("atlas") == [(1, 2, ref)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_cancel_does_not_disturb_other_bookings(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 20, 30)
        other_room = cal.book("zulu", 10, 20)
        assert first is not None
        assert second is not None
        assert other_room is not None
        assert cal.cancel(first) is True
        assert cal.bookings("atlas") == [(20, 30, second)]
        assert cal.bookings("zulu") == [(10, 20, other_room)]
        assert cal.book("atlas", 10, 20) is not None
        assert cal.cancel(second) is True
        assert cal.bookings("zulu") == [(10, 20, other_room)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_is_free_handles_overlap_shapes_and_boundaries(new_calendar):
    try:
        cal = new_calendar()
        assert cal.is_free("atlas", 0, 5) is True
        ref = cal.book("atlas", 10, 20)
        assert ref is not None
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 12, 18) is False
        assert cal.is_free("atlas", 5, 15) is False
        assert cal.is_free("atlas", 15, 25) is False
        assert cal.is_free("atlas", 0, 30) is False
        assert cal.is_free("atlas", 0, 10) is True
        assert cal.is_free("atlas", 20, 30) is True
        assert cal.is_free("zulu", 10, 20) is True
        assert cal.cancel(ref) is True
        assert cal.is_free("atlas", 10, 20) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_is_free_after_move(new_calendar):
    try:
        cal = new_calendar()
        ref = cal.book("atlas", 10, 20)
        assert ref is not None
        assert cal.move(ref, 30, 40) is True
        assert cal.is_free("atlas", 10, 20) is True
        assert cal.is_free("atlas", 30, 40) is False
        assert cal.is_free("atlas", 35, 36) is False
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_bookings_list_contents_order_and_fresh_list(new_calendar):
    try:
        cal = new_calendar()
        late = cal.book("atlas", 30, 40)
        early = cal.book("atlas", 10, 20)
        middle = cal.book("atlas", 20, 30)
        other = cal.book("zulu", 15, 25)
        assert late is not None
        assert early is not None
        assert middle is not None
        assert other is not None
        expected = [(10, 20, early), (20, 30, middle), (30, 40, late)]
        result = cal.bookings("atlas")
        assert result == expected
        result.clear()
        assert cal.bookings("atlas") == expected
        assert cal.bookings("zulu") == [(15, 25, other)]
        assert cal.bookings("missing") == []
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_bookings_reflect_cancel_and_move(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        third = cal.book("atlas", 50, 60)
        assert first is not None
        assert second is not None
        assert third is not None
        assert cal.cancel(second) is True
        assert cal.move(third, 25, 28) is True
        assert cal.bookings("atlas") == [(10, 20, first), (25, 28, third)]
        assert cal.move(first, 0, 5) is True
        assert cal.bookings("atlas") == [(0, 5, first), (25, 28, third)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_active_booking_and_self_overlap(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.move(first, 15, 25) is True
        assert cal.bookings("atlas") == [(15, 25, first), (30, 40, second)]
        assert cal.move(first, 12, 18) is True
        assert cal.bookings("atlas") == [(12, 18, first), (30, 40, second)]
        assert cal.move(first, 0, 30) is True
        assert cal.bookings("atlas") == [(0, 30, first), (30, 40, second)]
        assert cal.move(first, 0, 30) is True
        assert cal.bookings("atlas") == [(0, 30, first), (30, 40, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_adjacent_to_another_booking_is_allowed(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.move(first, 20, 30) is True
        assert cal.bookings("atlas") == [(20, 30, first), (30, 40, second)]
        assert cal.move(second, 40, 50) is True
        assert cal.bookings("atlas") == [(20, 30, first), (40, 50, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_conflict_returns_false_and_changes_nothing(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        for start, end in [(35, 45), (25, 45), (32, 38), (30, 40), (29, 31)]:
            assert cal.move(first, start, end) is False
            assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]
            assert cal.is_free("atlas", 10, 20) is False
            assert cal.is_free("atlas", 20, 30) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_unknown_or_cancelled_booking_returns_false(new_calendar):
    try:
        cal = new_calendar()
        other_cal = new_calendar()
        ref = cal.book("atlas", 10, 20)
        assert ref is not None
        assert cal.cancel(ref) is True
        assert cal.move(ref, 0, 5) is False
        assert cal.bookings("atlas") == []
        assert cal.is_free("atlas", 0, 5) is True
        foreign = other_cal.book("atlas", 1, 2)
        assert foreign is not None
        assert cal.move(foreign, 0, 5) is False
        assert cal.bookings("atlas") == []
        assert other_cal.bookings("atlas") == [(1, 2, foreign)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_ignores_bookings_in_other_rooms(new_calendar):
    try:
        cal = new_calendar()
        mine = cal.book("atlas", 10, 20)
        other = cal.book("zulu", 0, 100)
        assert mine is not None
        assert other is not None
        assert cal.move(mine, 5, 15) is True
        assert cal.bookings("atlas") == [(5, 15, mine)]
        assert cal.bookings("zulu") == [(0, 100, other)]
        assert cal.is_free("zulu", 0, 100) is False
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_move_into_freed_or_adjacent_space(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        assert cal.cancel(first) is True
        assert cal.move(second, 10, 20) is True
        assert cal.bookings("atlas") == [(10, 20, second)]
        assert cal.move(second, 20, 30) is True
        assert cal.bookings("atlas") == [(20, 30, second)]
        expect_move_value_error(cal, second, 30, 30)
        assert cal.bookings("atlas") == [(20, 30, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_invalid_book_raises_value_error_and_changes_nothing(new_calendar):
    try:
        cal = new_calendar()
        expect_book_value_error(cal, "atlas", 5, 5)
        expect_book_value_error(cal, "atlas", 6, 5)
        original = cal.book("atlas", 10, 20)
        assert original is not None
        expect_book_value_error(cal, "atlas", 15, 15)
        expect_book_value_error(cal, "atlas", 15, 10)
        expect_book_value_error(cal, "atlas", 20, 10)
        assert cal.bookings("atlas") == [(10, 20, original)]
        later = cal.book("atlas", 20, 25)
        assert later is not None
        assert later != original
        assert cal.bookings("atlas") == [(10, 20, original), (20, 25, later)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_invalid_is_free_raises_value_error(new_calendar):
    try:
        cal = new_calendar()
        expect_is_free_value_error(cal, "atlas", 5, 5)
        expect_is_free_value_error(cal, "atlas", 7, 5)
        ref = cal.book("atlas", 10, 20)
        assert ref is not None
        expect_is_free_value_error(cal, "atlas", 15, 15)
        expect_is_free_value_error(cal, "atlas", 15, 10)
        expect_is_free_value_error(cal, "atlas", 25, 25)
        assert cal.bookings("atlas") == [(10, 20, ref)]
        assert cal.is_free("atlas", 20, 25) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_invalid_move_on_active_booking_raises_value_error(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        second = cal.book("atlas", 30, 40)
        assert first is not None
        assert second is not None
        expect_move_value_error(cal, first, 15, 15)
        expect_move_value_error(cal, first, 15, 10)
        expect_move_value_error(cal, first, 35, 35)
        expect_move_value_error(cal, first, 25, 15)
        assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]
        assert cal.is_free("atlas", 20, 30) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_invalid_move_raises_before_inactive_check(new_calendar):
    try:
        cal = new_calendar()
        other_cal = new_calendar()
        ref = cal.book("atlas", 10, 20)
        assert ref is not None
        assert cal.cancel(ref) is True
        expect_move_value_error(cal, ref, 5, 5)
        expect_move_value_error(cal, ref, 5, 3)
        foreign = other_cal.book("atlas", 1, 2)
        assert foreign is not None
        expect_move_value_error(cal, foreign, 2, 2)
        expect_move_value_error(cal, foreign, 2, 1)
        assert cal.bookings("atlas") == []
        assert other_cal.bookings("atlas") == [(1, 2, foreign)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_unique_references_across_rooms_and_cancellations(new_calendar):
    try:
        cal = new_calendar()
        seen = set()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        assert first not in seen
        seen.add(first)
        other_room = cal.book("zulu", 10, 20)
        assert other_room is not None
        assert other_room not in seen
        seen.add(other_room)
        second = cal.book("atlas", 30, 40)
        assert second is not None
        assert second not in seen
        seen.add(second)
        assert cal.cancel(first) is True
        replacement = cal.book("atlas", 10, 20)
        assert replacement is not None
        assert replacement not in seen
        seen.add(replacement)
        assert cal.cancel(second) is True
        latest = cal.book("atlas", 30, 40)
        assert latest is not None
        assert latest not in seen
        seen.add(latest)
        assert cal.cancel(other_room) is True
        assert cal.cancel(replacement) is True
        assert cal.cancel(latest) is True
        final = cal.book("atlas", 0, 5)
        assert final is not None
        assert final not in seen
        seen.add(final)
        assert len(seen) == 6
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_book_after_cancel_uses_fresh_reference(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", 10, 20)
        assert first is not None
        assert cal.cancel(first) is True
        second = cal.book("atlas", 10, 20)
        assert second is not None
        assert second != first
        assert cal.bookings("atlas") == [(10, 20, second)]
        assert cal.cancel(first) is False
        assert cal.cancel(second) is True
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_multiple_calendars_are_independent(new_calendar):
    try:
        first_cal = new_calendar()
        second_cal = new_calendar()
        ref = first_cal.book("atlas", 10, 20)
        assert ref is not None
        assert second_cal.is_free("atlas", 10, 20) is True
        assert second_cal.bookings("atlas") == []
        assert second_cal.cancel(ref) is False
        assert second_cal.move(ref, 0, 5) is False
        assert first_cal.bookings("atlas") == [(10, 20, ref)]
        second_ref = second_cal.book("atlas", 10, 20)
        assert second_ref is not None
        assert second_cal.bookings("atlas") == [(10, 20, second_ref)]
        assert first_cal.bookings("atlas") == [(10, 20, ref)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError


def test_negative_and_zero_times_follow_same_interval_rules(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("atlas", -10, 0)
        second = cal.book("atlas", 0, 5)
        assert first is not None
        assert second is not None
        assert cal.book("atlas", -5, 1) is None
        assert cal.bookings("atlas") == [(-10, 0, first), (0, 5, second)]
        assert cal.is_free("atlas", -10, 0) is False
        assert cal.is_free("atlas", 5, 6) is True
        assert cal.move(first, -20, -10) is True
        assert cal.bookings("atlas") == [(-20, -10, first), (0, 5, second)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError
