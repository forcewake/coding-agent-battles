"""Contract tests for the booking calendar (BB-016)."""


def safe(callable_, label):
    try:
        return callable_()
    except Exception as exc:
        raise AssertionError("%s raised %r" % (label, exc))


def raises_value_error(callable_):
    try:
        callable_()
    except ValueError:
        return
    except Exception as exc:
        raise AssertionError("expected ValueError, got %r" % (exc,))
    raise AssertionError("expected ValueError")


def ids_of(entries):
    return [entry[2] for entry in entries]


def intervals_of(entries):
    return [(entry[0], entry[1]) for entry in entries]


def test_back_to_back_bookings_allowed(new_calendar):
    cal = new_calendar()
    assert safe(lambda: cal.book("atlas", 0, 10), "first book") is not None
    assert safe(lambda: cal.book("atlas", 10, 20), "touching book") is not None
    assert safe(lambda: cal.book("atlas", 20, 30), "second touching book") is not None


def test_overlapping_bookings_refused(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    assert first is not None
    assert safe(lambda: cal.book("r", 5, 15), "overlap book") is None
    assert safe(lambda: cal.book("r", 2, 8), "contained book") is None
    assert safe(lambda: cal.book("r", 0, 10), "identical book") is None
    assert safe(lambda: cal.book("r", 10, 15), "touching book") is not None
    assert safe(lambda: cal.book("r", 15, 20), "free book") is not None
    assert safe(lambda: cal.book("r", 20, 30), "free book") is not None
    assert safe(lambda: cal.book("r", 15, 25), "crossing book") is None


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    assert safe(lambda: cal.book("a", 0, 10), "book a") is not None
    assert safe(lambda: cal.book("b", 0, 10), "book b") is not None
    assert safe(lambda: cal.is_free("b", 5, 6), "is_free b") is False
    assert safe(lambda: cal.is_free("a", 5, 6), "is_free a") is False
    assert safe(lambda: cal.is_free("c", 0, 100), "is_free c") is True


def test_cancel_semantics(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    second = safe(lambda: cal.book("r", 10, 20), "book")
    assert first is not None and second is not None
    assert safe(lambda: cal.cancel(first), "cancel active") is True
    assert safe(lambda: cal.cancel(first), "cancel again") is False
    assert safe(lambda: cal.cancel("missing"), "cancel unknown") is False
    assert safe(lambda: cal.is_free("r", 0, 10), "is_free") is True
    assert safe(lambda: cal.book("r", 0, 10), "rebook") is not None


def test_ids_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    second = safe(lambda: cal.book("r", 10, 20), "book")
    assert first is not None and second is not None
    assert first != second
    assert safe(lambda: cal.cancel(first), "cancel") is True
    third = safe(lambda: cal.book("r", 20, 30), "book")
    assert third is not None
    assert third != first and third != second
    hash(first)


def test_move_to_free_interval(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    assert safe(lambda: cal.move(first, 20, 25), "move") is True
    assert ids_of(cal.bookings("r")) == [first]
    assert intervals_of(cal.bookings("r")) == [(20, 25)]


def test_move_never_conflicts_with_itself(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 5, 10), "book")
    assert safe(lambda: cal.move(first, 5, 10), "move same") is True
    assert safe(lambda: cal.move(first, 7, 12), "move self-overlap") is True
    assert intervals_of(cal.bookings("r")) == [(7, 12)]
    assert safe(lambda: cal.is_free("r", 5, 7), "is_free") is True


def test_move_conflict_refused_and_unchanged(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    other = safe(lambda: cal.book("r", 10, 20), "book")
    assert safe(lambda: cal.move(first, 5, 15), "move into conflict") is False
    assert safe(lambda: cal.move(first, 10, 20), "move onto other") is False
    assert intervals_of(cal.bookings("r")) == [(0, 10), (10, 20)]
    assert safe(lambda: cal.move(first, 1, 10), "move touching") is True
    assert intervals_of(cal.bookings("r")) == [(1, 10), (10, 20)]
    assert safe(lambda: cal.move(other, 25, 30), "move other") is True
    assert intervals_of(cal.bookings("r")) == [(1, 10), (25, 30)]


def test_move_inactive_or_unknown(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("r", 0, 10), "book")
    assert safe(lambda: cal.cancel(first), "cancel") is True
    assert safe(lambda: cal.move(first, 20, 25), "move cancelled") is False
    assert safe(lambda: cal.move("ghost", 0, 1), "move unknown") is False
    assert cal.bookings("r") == []


def test_move_keeps_room(new_calendar):
    cal = new_calendar()
    first = safe(lambda: cal.book("a", 0, 10), "book a")
    second = safe(lambda: cal.book("b", 5, 6), "book b")
    assert safe(lambda: cal.move(first, 5, 6), "move into b slot") is True
    assert ids_of(cal.bookings("a")) == [first]
    assert intervals_of(cal.bookings("a")) == [(5, 6)]
    assert intervals_of(cal.bookings("b")) == [(5, 6)]
    assert safe(lambda: cal.move(second, 100, 110), "move b") is True
    assert intervals_of(cal.bookings("b")) == [(100, 110)]
    assert intervals_of(cal.bookings("a")) == [(5, 6)]


def test_bookings_active_only_sorted_by_start(new_calendar):
    cal = new_calendar()
    late = safe(lambda: cal.book("r", 20, 30), "book")
    early = safe(lambda: cal.book("r", 0, 10), "book")
    middle = safe(lambda: cal.book("r", 10, 20), "book")
    assert safe(lambda: cal.book("s", 5, 6), "book other room") is not None
    ghost = safe(lambda: cal.book("r", 30, 40), "book")
    assert safe(lambda: cal.cancel(ghost), "cancel") is True
    entries = cal.bookings("r")
    assert ids_of(entries) == [early, middle, late]
    assert intervals_of(entries) == [(0, 10), (10, 20), (20, 30)]
    entries.clear()
    assert intervals_of(cal.bookings("r")) == [(0, 10), (10, 20), (20, 30)]


def test_value_errors_change_nothing(new_calendar):
    cal = new_calendar()
    raises_value_error(lambda: cal.book("r", 5, 5))
    raises_value_error(lambda: cal.book("r", 5, 3))
    assert cal.bookings("r") == []
    assert safe(lambda: cal.is_free("r", 0, 100), "is_free") is True
    first = safe(lambda: cal.book("r", 0, 10), "book")
    raises_value_error(lambda: cal.move(first, 7, 7))
    raises_value_error(lambda: cal.move(first, 7, 2))
    assert intervals_of(cal.bookings("r")) == [(0, 10)]
    raises_value_error(lambda: cal.is_free("r", 3, 3))
    raises_value_error(lambda: cal.is_free("r", 3, 1))
    assert intervals_of(cal.bookings("r")) == [(0, 10)]


def test_is_free_semantics(new_calendar):
    cal = new_calendar()
    assert safe(lambda: cal.is_free("r", 0, 10), "is_free") is True
    first = safe(lambda: cal.book("r", 0, 10), "book")
    assert safe(lambda: cal.is_free("r", 0, 10), "is_free") is False
    assert safe(lambda: cal.is_free("r", 10, 15), "is_free touching") is True
    assert safe(lambda: cal.is_free("r", 9, 11), "is_free crossing") is False
    assert safe(lambda: cal.cancel(first), "cancel") is True
    assert safe(lambda: cal.is_free("r", 0, 10), "is_free after cancel") is True
