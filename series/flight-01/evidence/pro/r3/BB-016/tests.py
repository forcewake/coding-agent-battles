"""Contract tests for the booking calendar. No assumptions about id values."""


def test_back_to_back_bookings_are_allowed(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 0, 10)
    second = cal.book("r", 10, 20)
    assert first is not None
    assert second is not None


def test_book_overlapping_returns_none_and_changes_nothing(new_calendar):
    cal = new_calendar()
    cal.book("r", 10, 20)
    before = cal.bookings("r")
    assert cal.book("r", 15, 18) is None
    assert cal.book("r", 5, 25) is None
    assert cal.book("r", 19, 21) is None
    assert cal.book("r", 0, 11) is None
    assert cal.bookings("r") == before


def test_book_invalid_interval_raises_and_changes_nothing(new_calendar):
    cal = new_calendar()
    cal.book("r", 0, 10)
    before = cal.bookings("r")
    for bad in ((5, 5), (7, 3)):
        try:
            cal.book("r", *bad)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("book must raise ValueError, nothing else")
        else:
            raise AssertionError("book must raise ValueError for start >= end")
    assert cal.bookings("r") == before


def test_book_invalid_on_empty_calendar(new_calendar):
    cal = new_calendar()
    for bad in ((1, 1), (4, 4), (2, 1)):
        try:
            cal.book("r", *bad)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("book must raise ValueError, nothing else")
        else:
            raise AssertionError("book must raise ValueError for start >= end")
    assert cal.bookings("r") == []


def test_move_invalid_interval_raises_and_changes_nothing(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    before = cal.bookings("r")
    for args in ((bid, 5, 5), (bid, 9, 2), ("ghost", 5, 5)):
        try:
            cal.move(*args)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("move must raise ValueError, nothing else")
        else:
            raise AssertionError("move must raise ValueError for start >= end")
    assert cal.bookings("r") == before


def test_is_free_invalid_interval_raises(new_calendar):
    cal = new_calendar()
    for bad in ((4, 4), (6, 1)):
        try:
            cal.is_free("r", *bad)
        except ValueError:
            pass
        except Exception:
            raise AssertionError("is_free must raise ValueError, nothing else")
        else:
            raise AssertionError("is_free must raise ValueError for start >= end")


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    assert cal.book("alpha", 0, 10) is not None
    assert cal.is_free("beta", 0, 10)
    assert cal.book("beta", 0, 10) is not None
    assert len(cal.bookings("alpha")) == 1
    assert len(cal.bookings("beta")) == 1


def test_is_free_matches_contract(new_calendar):
    cal = new_calendar()
    cal.book("r", 10, 20)
    assert cal.is_free("r", 0, 10)
    assert not cal.is_free("r", 0, 11)
    assert not cal.is_free("r", 10, 20)
    assert not cal.is_free("r", 15, 25)
    assert not cal.is_free("r", 5, 25)
    assert cal.is_free("r", 20, 30)
    assert cal.is_free("r", 21, 30)


def test_empty_calendar_is_free(new_calendar):
    cal = new_calendar()
    assert cal.is_free("any", 0, 1000000000)


def test_cancel_removes_booking_and_frees_interval(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 10, 20)
    cal.book("r", 30, 40)
    assert not cal.is_free("r", 10, 20)
    assert cal.cancel(bid) is True
    assert cal.is_free("r", 10, 20)
    assert not cal.is_free("r", 30, 40)
    got = cal.bookings("r")
    assert len(got) == 1
    assert got[0][0] == 30 and got[0][1] == 40


def test_cancel_unknown_returns_false(new_calendar):
    cal = new_calendar()
    cal.book("r", 0, 10)
    for ghost in ("ghost", None):
        try:
            result = cal.cancel(ghost)
        except Exception:
            raise AssertionError("cancel on unknown id must return False, not raise")
        assert result is False


def test_cancel_second_time_returns_false(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    assert cal.cancel(bid) is True
    assert cal.cancel(bid) is False


def test_move_returns_false_for_inactive(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    assert cal.cancel(bid) is True
    assert cal.move(bid, 20, 30) is False
    assert cal.bookings("r") == []
    for ghost in ("ghost", 99999):
        try:
            result = cal.move(ghost, 0, 1)
        except Exception:
            raise AssertionError("move on unknown id must return False, not raise")
        assert result is False


def test_move_conflict_with_other_rejected(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    other = cal.book("r", 15, 25)
    before = cal.bookings("r")
    assert cal.move(bid, 20, 22) is False
    assert cal.move(bid, 10, 16) is False
    assert cal.move(bid, 24, 26) is False
    assert cal.bookings("r") == before
    assert cal.move(bid, 5, 12) is True
    got = cal.bookings("r")
    assert len(got) == 2
    by_id = {b[2]: b for b in got}
    assert by_id[bid][0] == 5 and by_id[bid][1] == 12
    assert by_id[other][0] == 15 and by_id[other][1] == 25


def test_move_does_not_conflict_with_itself(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 5, 10)
    assert cal.move(bid, 5, 10) is True
    assert cal.move(bid, 6, 9) is True


def test_move_frees_old_and_blocks_new(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    assert cal.move(bid, 50, 60) is True
    assert cal.is_free("r", 0, 10)
    assert not cal.is_free("r", 50, 60)


def test_move_stays_in_same_room(new_calendar):
    cal = new_calendar()
    cal.book("other", 40, 50)
    bid = cal.book("r", 0, 10)
    assert cal.move(bid, 40, 50) is True
    assert not cal.is_free("r", 40, 50)
    assert not cal.is_free("other", 40, 50)
    assert cal.is_free("r", 0, 10)


def test_move_ignores_other_rooms(new_calendar):
    cal = new_calendar()
    cal.book("other", 25, 30)
    bid = cal.book("r", 0, 10)
    assert cal.move(bid, 25, 30) is True
    got = cal.bookings("r")
    assert len(got) == 1
    assert got[0][0] == 25 and got[0][1] == 30


def test_move_touching_other_booking_allowed(new_calendar):
    cal = new_calendar()
    bid = cal.book("r", 0, 10)
    cal.book("r", 20, 30)
    assert cal.move(bid, 30, 40) is True


def test_bookings_sorted_by_start(new_calendar):
    cal = new_calendar()
    for start, end in ((30, 40), (0, 10), (60, 70), (45, 55), (15, 20)):
        assert cal.book("r", start, end) is not None
    got = cal.bookings("r")
    assert len(got) == 5
    assert [b[0] for b in got] == [0, 15, 30, 45, 60]


def test_bookings_returns_fresh_list(new_calendar):
    cal = new_calendar()
    cal.book("r", 0, 10)
    cal.book("r", 20, 30)
    first = cal.bookings("r")
    first.clear()
    assert len(cal.bookings("r")) == 2


def test_ids_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 0, 1)
    second = cal.book("r", 2, 3)
    assert first != second
    assert cal.cancel(first) is True
    third = cal.book("r", 4, 5)
    assert third != first
    assert third != second


def test_every_new_booking_gets_a_new_id(new_calendar):
    cal = new_calendar()
    seen = set()
    for i in range(50):
        bid = cal.book("r", 100 * i, 100 * i + 1)
        assert bid is not None
        assert bid not in seen
        seen.add(bid)


def test_negative_times_work(new_calendar):
    cal = new_calendar()
    assert cal.book("r", -10, -5) is not None
    assert cal.book("r", -5, 0) is not None
    assert cal.book("r", -7, -6) is None
    assert cal.book("r", -10, -9) is None
