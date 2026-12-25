"""Behaviour tests for the booking calendar contract."""


def test_book_conflicts_and_fresh_ids(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 100, 200)
    assert first is not None
    assert cal.book("atlas", 100, 200) is None
    assert cal.book("atlas", 120, 180) is None
    assert cal.book("atlas", 90, 150) is None
    assert cal.book("atlas", 90, 101) is None
    assert cal.book("atlas", 199, 300) is None
    second = cal.book("atlas", 200, 300)     # starts exactly at the first end
    assert second is not None
    third = cal.book("atlas", 0, 100)        # ends exactly at the first start
    assert third is not None
    other = cal.book("boreas", 100, 200)     # same clock, other room
    assert other is not None
    assert second != first and third != first and third != second
    assert other != first and other != second and other != third
    assert cal.bookings("atlas") == [(0, 100, third), (100, 200, first), (200, 300, second)]
    assert cal.bookings("boreas") == [(100, 200, other)]


def test_cancel_once_and_frees_the_room(new_calendar):
    cal = new_calendar()
    ident = cal.book("atlas", 0, 10)
    assert ident is not None
    assert cal.cancel(ident)
    assert not cal.cancel(ident)
    assert cal.is_free("atlas", 0, 10)
    again = cal.book("atlas", 0, 10)
    assert again is not None
    assert again != ident


def test_degenerate_intervals_raise_value_error(new_calendar):
    cal = new_calendar()
    occupant = cal.book("atlas", 0, 10)
    assert occupant is not None
    for start, end in ((7, 7), (8, 2)):
        try:
            cal.book("atlas", start, end)
        except ValueError:
            pass
        else:
            assert False, "book must raise ValueError when start >= end"
        try:
            cal.move(occupant, start, end)
        except ValueError:
            pass
        else:
            assert False, "move must raise ValueError when start >= end"
        try:
            cal.is_free("atlas", start, end)
        except ValueError:
            pass
        else:
            assert False, "is_free must raise ValueError when start >= end"
    assert cal.is_free("atlas", 10, 20)
    assert cal.bookings("atlas") == [(0, 10, occupant)]
    fresh = new_calendar()
    try:
        fresh.book("calm", 4, 4)
    except ValueError:
        pass
    else:
        assert False, "book must raise ValueError on an empty room too"
    assert fresh.bookings("calm") == []
    try:
        fresh.is_free("calm", 2, 1)
    except ValueError:
        pass
    else:
        assert False, "is_free must raise ValueError on an empty room too"


def test_move_rebooks_within_the_room(new_calendar):
    cal = new_calendar()
    ident = cal.book("atlas", 0, 10)
    assert ident is not None
    blocker = cal.book("atlas", 20, 30)
    assert blocker is not None
    assert cal.move(ident, 5, 15)            # a booking never conflicts with itself
    assert cal.bookings("atlas") == [(5, 15, ident), (20, 30, blocker)]
    assert cal.move(ident, 5, 15)            # same interval again is fine
    assert not cal.move(ident, 10, 25)       # overlaps the blocker
    assert cal.bookings("atlas") == [(5, 15, ident), (20, 30, blocker)]
    assert not cal.is_free("atlas", 5, 15)
    assert cal.move(ident, 15, 20)           # touches the blocker
    assert cal.bookings("atlas") == [(15, 20, ident), (20, 30, blocker)]
    assert cal.is_free("atlas", 0, 15)


def test_move_needs_an_active_booking(new_calendar):
    cal = new_calendar()
    ident = cal.book("atlas", 0, 10)
    assert ident is not None
    assert cal.cancel(ident)
    assert not cal.move(ident, 0, 10)
    try:
        cal.move(ident, 3, 3)                # validation precedes the active check
    except ValueError:
        pass
    else:
        assert False, "move must raise ValueError even for an inactive booking"
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10)


def test_bookings_reports_active_bookings_by_start(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 50, 60)
    assert late is not None
    early = cal.book("atlas", 0, 10)
    assert early is not None
    mid = cal.book("atlas", 20, 30)
    assert mid is not None
    other = cal.book("boreas", 5, 15)
    assert other is not None
    listing = cal.bookings("atlas")
    assert listing == [(0, 10, early), (20, 30, mid), (50, 60, late)]
    listing.clear()                          # every call returns a new list
    assert cal.bookings("atlas") == [(0, 10, early), (20, 30, mid), (50, 60, late)]
    assert cal.bookings("boreas") == [(5, 15, other)]
    assert cal.bookings("calm") == []
    assert cal.cancel(mid)
    assert cal.bookings("atlas") == [(0, 10, early), (50, 60, late)]


def test_rooms_do_not_interfere(new_calendar):
    cal = new_calendar()
    ids = []
    for room in ("atlas", "boreas", "calm"):
        ident = cal.book(room, 0, 100)
        assert ident is not None
        ids.append(ident)
    assert len(set(ids)) == 3                # ids stay unique for the calendar
    assert not cal.is_free("atlas", 50, 60)
    assert cal.book("atlas", 10, 20) is None     # atlas is busy
    extra = cal.book("delta", 10, 20)            # another room at the same clock
    assert extra is not None
    assert extra not in ids


def test_is_free_reports_overlap_only(new_calendar):
    cal = new_calendar()
    assert cal.is_free("atlas", 0, 10)
    ident = cal.book("atlas", 10, 20)
    assert ident is not None
    assert cal.is_free("atlas", 0, 10)       # ends where the booking starts
    assert cal.is_free("atlas", 9, 10)
    assert cal.is_free("atlas", 20, 30)      # starts where the booking ends
    assert not cal.is_free("atlas", 9, 11)
    assert not cal.is_free("atlas", 10, 20)
    assert not cal.is_free("atlas", 15, 16)
    assert not cal.is_free("atlas", 19, 21)
    assert not cal.is_free("atlas", 0, 100)
    assert cal.is_free("boreas", 10, 20)
