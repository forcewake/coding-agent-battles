"""Behaviour tests for the booking calendar contract.

Every call into the calendar is wrapped, so a faulty build can only fail a
test with AssertionError. Booking ids are opaque: they are stored, compared
with each other, and passed back to the calendar, never inspected.
"""


def fresh(new_calendar):
    """A brand-new empty calendar, or an AssertionError."""
    try:
        cal = new_calendar()
        broke = False
    except Exception:
        broke = True
    assert not broke
    return cal


def book_ok(cal, room, start, end):
    """book() must accept this free interval and return a new id."""
    try:
        result = cal.book(room, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and result is not None
    return result


def book_refused(cal, room, start, end):
    """book() must reject this busy interval by returning None."""
    try:
        result = cal.book(room, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and result is None


def book_must_raise(cal, room, start, end):
    """book() must raise ValueError for start >= end, and nothing else."""
    outcome = "returned"
    try:
        cal.book(room, start, end)
    except ValueError:
        outcome = "ok"
    except Exception:
        outcome = "wrong"
    assert outcome == "ok"


def cancel_ok(cal, ref):
    try:
        result = cal.cancel(ref)
        broke = False
    except Exception:
        broke = True
    assert not broke and result


def cancel_refused(cal, ref):
    try:
        result = cal.cancel(ref)
        broke = False
    except Exception:
        broke = True
    assert not broke and not result


def move_ok(cal, ref, start, end):
    try:
        result = cal.move(ref, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and result


def move_refused(cal, ref, start, end):
    try:
        result = cal.move(ref, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and not result


def move_must_raise(cal, ref, start, end):
    """move() must raise ValueError for start >= end before anything else."""
    outcome = "returned"
    try:
        cal.move(ref, start, end)
    except ValueError:
        outcome = "ok"
    except Exception:
        outcome = "wrong"
    assert outcome == "ok"


def free_must_raise(cal, room, start, end):
    outcome = "returned"
    try:
        cal.is_free(room, start, end)
    except ValueError:
        outcome = "ok"
    except Exception:
        outcome = "wrong"
    assert outcome == "ok"


def assert_free(cal, room, start, end):
    try:
        result = cal.is_free(room, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and result


def assert_busy(cal, room, start, end):
    try:
        result = cal.is_free(room, start, end)
        broke = False
    except Exception:
        broke = True
    assert not broke and not result


def assert_bookings(cal, room, expected):
    try:
        result = cal.bookings(room)
        broke = False
    except Exception:
        broke = True
    assert not broke and result == expected


# --- book ---

def test_book_records_the_booking(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 10, 20)
    assert_busy(cal, "atlas", 10, 20)
    assert_free(cal, "atlas", 20, 21)
    assert_bookings(cal, "atlas", [(10, 20, b)])
    assert_bookings(cal, "borealis", [])


def test_ids_are_unique(new_calendar):
    cal = fresh(new_calendar)
    a = book_ok(cal, "atlas", 0, 10)
    b = book_ok(cal, "borealis", 0, 10)
    c = book_ok(cal, "atlas", 10, 20)
    assert a != b
    assert a != c
    assert b != c


def test_ids_are_never_reused(new_calendar):
    cal = fresh(new_calendar)
    first = book_ok(cal, "atlas", 0, 10)
    cancel_ok(cal, first)
    second = book_ok(cal, "atlas", 0, 10)
    assert second != first


def test_book_rejects_every_overlapping_interval(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 10, 20)
    book_refused(cal, "atlas", 10, 20)
    book_refused(cal, "atlas", 12, 15)
    book_refused(cal, "atlas", 5, 15)
    book_refused(cal, "atlas", 15, 25)
    book_refused(cal, "atlas", 5, 25)
    book_refused(cal, "atlas", 9, 11)
    book_refused(cal, "atlas", 19, 21)
    assert_busy(cal, "atlas", 10, 20)
    assert_bookings(cal, "atlas", [(10, 20, b)])


def test_book_allows_back_to_back(new_calendar):
    cal = fresh(new_calendar)
    middle = book_ok(cal, "atlas", 10, 20)
    before = book_ok(cal, "atlas", 0, 10)
    after = book_ok(cal, "atlas", 20, 30)
    assert_bookings(cal, "atlas", [(0, 10, before), (10, 20, middle), (20, 30, after)])
    assert_busy(cal, "atlas", 0, 10)
    assert_busy(cal, "atlas", 10, 20)
    assert_busy(cal, "atlas", 20, 30)
    assert_free(cal, "atlas", 30, 40)


def test_rooms_do_not_affect_each_other(new_calendar):
    cal = fresh(new_calendar)
    a = book_ok(cal, "atlas", 0, 100)
    b = book_ok(cal, "borealis", 0, 100)
    assert a != b
    assert_busy(cal, "atlas", 0, 100)
    assert_busy(cal, "borealis", 0, 100)
    assert_free(cal, "cave", 0, 100)
    book_refused(cal, "atlas", 40, 60)
    assert_busy(cal, "borealis", 40, 60)
    assert_bookings(cal, "atlas", [(0, 100, a)])
    assert_bookings(cal, "borealis", [(0, 100, b)])


def test_book_validation_comes_first(new_calendar):
    cal = fresh(new_calendar)
    book_must_raise(cal, "atlas", 5, 5)
    book_must_raise(cal, "atlas", 7, 3)
    assert_bookings(cal, "atlas", [])
    b = book_ok(cal, "atlas", 0, 10)
    book_must_raise(cal, "atlas", 5, 5)
    book_must_raise(cal, "atlas", 8, 8)
    assert_bookings(cal, "atlas", [(0, 10, b)])
    assert_busy(cal, "atlas", 0, 10)


# --- is_free ---

def test_is_free_on_empty_and_other_rooms(new_calendar):
    cal = fresh(new_calendar)
    assert_free(cal, "atlas", 0, 10)
    b = book_ok(cal, "borealis", 0, 10)
    assert_free(cal, "atlas", 0, 10)
    assert_busy(cal, "borealis", 0, 10)
    assert_bookings(cal, "atlas", [])
    assert_bookings(cal, "borealis", [(0, 10, b)])


def test_is_free_geometry(new_calendar):
    cal = fresh(new_calendar)
    book_ok(cal, "atlas", 10, 20)
    book_ok(cal, "atlas", 30, 40)
    assert_free(cal, "atlas", 0, 10)
    assert_free(cal, "atlas", 20, 30)
    assert_free(cal, "atlas", 22, 28)
    assert_free(cal, "atlas", 40, 50)
    assert_busy(cal, "atlas", 5, 15)
    assert_busy(cal, "atlas", 12, 18)
    assert_busy(cal, "atlas", 18, 22)
    assert_busy(cal, "atlas", 28, 32)
    assert_busy(cal, "atlas", 32, 38)
    assert_busy(cal, "atlas", 0, 100)
    assert_busy(cal, "atlas", 9, 11)
    assert_busy(cal, "atlas", 19, 21)
    assert_busy(cal, "atlas", 29, 31)
    assert_busy(cal, "atlas", 39, 41)


def test_is_free_validation(new_calendar):
    cal = fresh(new_calendar)
    free_must_raise(cal, "atlas", 5, 5)
    free_must_raise(cal, "atlas", 9, 2)
    b = book_ok(cal, "atlas", 0, 10)
    free_must_raise(cal, "atlas", 5, 5)
    free_must_raise(cal, "atlas", 12, 12)
    assert_busy(cal, "atlas", 0, 10)


# --- bookings ---

def test_bookings_ordered_by_start(new_calendar):
    cal = fresh(new_calendar)
    late = book_ok(cal, "atlas", 30, 40)
    early = book_ok(cal, "atlas", 0, 10)
    mid = book_ok(cal, "atlas", 15, 25)
    other = book_ok(cal, "borealis", 5, 35)
    assert_bookings(cal, "atlas", [(0, 10, early), (15, 25, mid), (30, 40, late)])
    assert_bookings(cal, "borealis", [(5, 35, other)])


def test_bookings_exclude_cancelled_bookings(new_calendar):
    cal = fresh(new_calendar)
    a = book_ok(cal, "atlas", 0, 10)
    b = book_ok(cal, "atlas", 20, 30)
    cancel_ok(cal, a)
    assert_bookings(cal, "atlas", [(20, 30, b)])
    assert_free(cal, "atlas", 0, 10)
    assert_busy(cal, "atlas", 20, 30)


def test_bookings_returns_a_new_list(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    assert_bookings(cal, "atlas", [(0, 10, b)])
    ok = False
    try:
        listing = cal.bookings("atlas")
        if listing == [(0, 10, b)]:
            listing.append("marker")
            ok = True
    except Exception:
        ok = False
    assert ok
    assert_bookings(cal, "atlas", [(0, 10, b)])


# --- cancel ---

def test_cancel_frees_the_interval(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    cancel_ok(cal, b)
    assert_free(cal, "atlas", 0, 10)
    assert_bookings(cal, "atlas", [])
    replacement = book_ok(cal, "atlas", 0, 10)
    assert replacement != b
    assert_busy(cal, "atlas", 0, 10)


def test_cancel_twice_reports_failure(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    cancel_ok(cal, b)
    cancel_refused(cal, b)
    cancel_refused(cal, b)
    assert_free(cal, "atlas", 0, 10)


def test_cancel_leaves_other_bookings_alone(new_calendar):
    cal = fresh(new_calendar)
    a = book_ok(cal, "atlas", 0, 10)
    b = book_ok(cal, "atlas", 20, 30)
    q = book_ok(cal, "borealis", 0, 10)
    cancel_ok(cal, b)
    assert_bookings(cal, "atlas", [(0, 10, a)])
    assert_bookings(cal, "borealis", [(0, 10, q)])
    assert_busy(cal, "atlas", 0, 10)
    assert_busy(cal, "borealis", 0, 10)
    assert_free(cal, "atlas", 20, 30)


# --- move ---

def test_move_replaces_the_interval_in_place(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    move_ok(cal, b, 5, 15)
    assert_bookings(cal, "atlas", [(5, 15, b)])
    assert_busy(cal, "atlas", 5, 15)
    assert_busy(cal, "atlas", 7, 8)
    assert_free(cal, "atlas", 0, 5)
    assert_free(cal, "atlas", 15, 20)
    assert_bookings(cal, "borealis", [])


def test_move_never_conflicts_with_itself(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    move_ok(cal, b, 0, 10)
    move_ok(cal, b, 5, 15)
    move_ok(cal, b, 9, 12)
    assert_bookings(cal, "atlas", [(9, 12, b)])


def test_move_refused_when_it_overlaps_another(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    c = book_ok(cal, "atlas", 20, 30)
    move_refused(cal, b, 19, 21)
    move_refused(cal, b, 25, 28)
    move_refused(cal, b, 5, 25)
    assert_bookings(cal, "atlas", [(0, 10, b), (20, 30, c)])
    move_ok(cal, b, 0, 20)
    assert_bookings(cal, "atlas", [(0, 20, b), (20, 30, c)])


def test_move_refused_for_inactive_booking(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    cancel_ok(cal, b)
    move_refused(cal, b, 0, 10)
    move_refused(cal, b, 40, 50)
    assert_bookings(cal, "atlas", [])
    assert_free(cal, "atlas", 0, 10)
    assert_free(cal, "atlas", 40, 50)


def test_move_validation_comes_first(new_calendar):
    cal = fresh(new_calendar)
    b = book_ok(cal, "atlas", 0, 10)
    c = book_ok(cal, "atlas", 20, 30)
    move_must_raise(cal, b, 10, 10)
    move_must_raise(cal, b, 9, 2)
    move_must_raise(cal, b, 25, 25)
    assert_bookings(cal, "atlas", [(0, 10, b), (20, 30, c)])
    cancel_ok(cal, b)
    move_must_raise(cal, b, 5, 5)
    assert_bookings(cal, "atlas", [(20, 30, c)])


def test_move_into_slots_freed_by_cancel_or_move(new_calendar):
    cal = fresh(new_calendar)
    a = book_ok(cal, "atlas", 0, 10)
    b = book_ok(cal, "atlas", 20, 30)
    cancel_ok(cal, a)
    move_ok(cal, b, 0, 10)
    assert_bookings(cal, "atlas", [(0, 10, b)])
    assert_free(cal, "atlas", 20, 30)
    c = book_ok(cal, "atlas", 20, 30)
    assert_bookings(cal, "atlas", [(0, 10, b), (20, 30, c)])
