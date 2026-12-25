"""Behavioural tests for the room booking calendar contract."""


def test_half_open_boundaries(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    b1 = call(cal.book, "atlas", 10, 20)
    assert b1 is not None
    assert call(cal.is_free, "atlas", 20, 30) is True
    assert call(cal.is_free, "atlas", 0, 10) is True
    assert call(cal.is_free, "atlas", 0, 11) is False
    assert call(cal.is_free, "atlas", 19, 30) is False
    assert call(cal.is_free, "atlas", 5, 25) is False
    assert call(cal.is_free, "atlas", 10, 20) is False
    assert call(cal.is_free, "atlas", 11, 19) is False
    b2 = call(cal.book, "atlas", 20, 30)
    assert b2 is not None and b2 != b1
    b3 = call(cal.book, "atlas", 0, 10)
    assert b3 is not None and b3 != b1 and b3 != b2
    b4 = call(cal.book, "atlas", 30, 40)
    b5 = call(cal.book, "atlas", -10, 0)
    assert b4 is not None and b5 is not None
    assert b4 != b1 and b4 != b2 and b4 != b3
    assert b5 != b1 and b5 != b2 and b5 != b3 and b5 != b4
    assert call(cal.book, "atlas", 9, 10) is None
    assert call(cal.book, "atlas", 30, 31) is None
    assert call(cal.book, "atlas", -1, 1) is None
    assert call(cal.book, "atlas", 10, 20) is None
    assert call(cal.is_free, "atlas", 0, 30) is False
    assert call(cal.is_free, "atlas", 30, 40) is False
    assert call(cal.bookings, "atlas") == [
        (-10, 0, b5),
        (0, 10, b3),
        (10, 20, b1),
        (20, 30, b2),
        (30, 40, b4),
    ]


def test_rooms_independent_and_string_rooms(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    rooms = ["alpha", "beta", "", "room-with-a-very-long-name-xyz"]
    ids = []
    for r in rooms:
        bid = call(cal.book, r, 10, 20)
        assert bid is not None
        call(hash, bid)
        for prev in ids:
            assert bid != prev
        ids.append(bid)
    for i, r in enumerate(rooms):
        assert call(cal.bookings, r) == [(10, 20, ids[i])]
        assert call(cal.is_free, r, 15, 25) is False
        assert call(cal.is_free, r, 20, 25) is True

    for i, r in enumerate(rooms):
        other = rooms[(i + 1) % len(rooms)]
        assert call(cal.book, other, 12, 18) is None
    extra = call(cal.book, "beta", 20, 25)
    assert extra is not None

    assert call(cal.move, ids[0], 20, 30) is True
    assert call(cal.bookings, "alpha") == [(20, 30, ids[0])]
    assert call(cal.bookings, "beta") == [(10, 20, ids[1]), (20, 25, extra)]
    assert call(cal.is_free, "alpha", 10, 20) is True
    assert call(cal.is_free, "beta", 20, 22) is False
    assert call(cal.book, "beta", 15, 20) is None
    assert call(cal.book, "", 15, 20) is None
    assert call(cal.move, ids[2], 10, 20) is True
    assert call(cal.move, ids[2], 25, 35) is True
    assert call(cal.bookings, "") == [(25, 35, ids[2])]


def test_validation_raises_value_error_first_and_changes_nothing(new_calendar):
    cal = new_calendar()

    def must_ve(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        except Exception:
            raise AssertionError("expected ValueError, got other exception")
        raise AssertionError("expected ValueError")

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    b1 = call(cal.book, "r", 10, 20)
    assert b1 is not None

    for s, e in [(5, 5), (20, 10), (15, 15), (0, 0), (-5, -10), (10**12, 10**12 - 1)]:
        must_ve(cal.book, "r", s, e)
        must_ve(cal.book, "other", s, e)
        must_ve(cal.is_free, "r", s, e)
        must_ve(cal.is_free, "empty-room", s, e)
        must_ve(cal.move, b1, s, e)
        must_ve(cal.move, None, s, e)

    assert call(cal.bookings, "r") == [(10, 20, b1)]
    assert call(cal.bookings, "other") == []
    assert call(cal.is_free, "r", 10, 20) is False
    assert call(cal.is_free, "r", 20, 25) is True
    assert call(cal.cancel, b1) is True
    must_ve(cal.move, b1, 7, 7)
    must_ve(cal.move, b1, 9, 3)
    assert call(cal.bookings, "r") == []
    assert call(cal.cancel, b1) is False


def test_cancel_lifecycle_and_id_never_reused(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    seen = []
    b1 = call(cal.book, "a", 10, 20)
    b2 = call(cal.book, "b", 10, 20)
    assert b1 is not None and b2 is not None and b1 != b2
    seen.extend([b1, b2])
    assert call(cal.cancel, None) is False
    assert call(cal.cancel, b1) is True
    assert call(cal.cancel, b1) is False
    assert call(cal.cancel, None) is False
    assert call(cal.bookings, "a") == []
    assert call(cal.bookings, "b") == [(10, 20, b2)]
    assert call(cal.is_free, "a", 10, 20) is True
    assert call(cal.move, b1, 50, 60) is False
    assert call(cal.bookings, "a") == []

    for k in range(30):
        bid = call(cal.book, "a", 10, 20)
        assert bid is not None
        call(hash, bid)
        assert bid not in seen
        seen.append(bid)
        assert call(cal.move, bid, 30, 40) is True
        assert call(cal.cancel, bid) is True
        assert call(cal.cancel, bid) is False

    b3 = call(cal.book, "a", 10, 20)
    assert b3 is not None and b3 not in seen
    assert call(cal.move, b2, 10, 15) is True
    assert call(cal.bookings, "b") == [(10, 15, b2)]
    assert call(cal.cancel, b3) is True
    assert call(cal.cancel, b2) is True
    assert call(cal.cancel, b2) is False


def test_move_success_self_and_conflict_atomicity(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    b1 = call(cal.book, "r", 10, 20)
    b2 = call(cal.book, "r", 30, 40)
    b_other = call(cal.book, "other", 50, 60)
    assert b1 is not None and b2 is not None and b_other is not None

    assert call(cal.move, b1, 10, 20) is True
    assert call(cal.move, b1, 5, 15) is True
    assert call(cal.bookings, "r") == [(5, 15, b1), (30, 40, b2)]
    assert call(cal.is_free, "r", 15, 20) is True
    assert call(cal.is_free, "r", 5, 15) is False

    before = call(cal.bookings, "r")
    assert call(cal.move, b1, 35, 45) is False
    assert call(cal.bookings, "r") == before
    assert call(cal.move, b1, 39, 50) is False
    assert call(cal.bookings, "r") == before
    assert call(cal.move, b1, 25, 35) is False
    assert call(cal.bookings, "r") == before
    assert call(cal.move, b1, 0, 100) is False
    assert call(cal.bookings, "r") == before

    assert call(cal.move, b1, 50, 60) is True
    assert call(cal.bookings, "r") == [(30, 40, b2), (50, 60, b1)]
    assert call(cal.bookings, "other") == [(50, 60, b_other)]
    assert call(cal.is_free, "r", 5, 15) is True
    assert call(cal.is_free, "r", 50, 60) is False

    assert call(cal.move, b2, 60, 70) is True
    assert call(cal.move, b1, 30, 40) is True
    assert call(cal.bookings, "r") == [(30, 40, b1), (60, 70, b2)]

    assert call(cal.cancel, b1) is True
    before_cancelled = call(cal.bookings, "r")
    assert call(cal.move, b1, 100, 110) is False
    assert call(cal.bookings, "r") == before_cancelled
    assert call(cal.move, None, 100, 110) is False
    assert call(cal.bookings, "r") == before_cancelled


def test_bookings_sorted_and_returns_fresh_list(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    assert call(cal.bookings, "r") == []
    specs = [(50, 60), (-10, 0), (0, 5), (100, 200), (30, 31), (-50, -40)]
    ids = []
    for s, e in specs:
        bid = call(cal.book, "r", s, e)
        assert bid is not None
        ids.append(bid)
    expected_pairs = sorted(zip(specs, ids), key=lambda pair: pair[0][0])
    expected = [(se[0], se[1], bid) for se, bid in expected_pairs]
    got1 = call(cal.bookings, "r")
    got2 = call(cal.bookings, "r")
    assert isinstance(got1, list)
    assert got1 == expected
    assert got1 is not got2
    try:
        got1.append("corruption")
        got1.reverse()
        got1[0] = "corruption"
    except Exception:
        raise AssertionError("bookings did not return a mutable new list")
    assert call(cal.bookings, "r") == expected
    assert call(cal.bookings, "unknown-room") == []
    assert call(cal.bookings, "unknown-room") is not call(cal.bookings, "unknown-room")


def test_large_negative_and_open_ended_spans(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    big = 10**15
    b1 = call(cal.book, "r", -big, -big + 100)
    b2 = call(cal.book, "r", big - 100, big)
    assert b1 is not None and b2 is not None
    assert call(cal.is_free, "r", -big + 50, big - 50) is False
    assert call(cal.is_free, "r", -big + 100, big - 100) is True
    assert call(cal.is_free, "r", -big - 50, -big) is True
    assert call(cal.book, "r", -big - 10, -big + 1) is None
    assert call(cal.move, b1, -big - 200, -big - 100) is True
    assert call(cal.is_free, "r", -big, -big + 100) is True
    assert call(cal.move, b2, -big - 100, 0) is True
    assert call(cal.bookings, "r") == [
        (-big - 200, -big - 100, b1),
        (-big - 100, 0, b2),
    ]


def test_opaque_hashable_ids(new_calendar):
    cal = new_calendar()

    def call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            raise AssertionError("unexpected exception from calendar method")

    ids = []
    for k in range(50):
        room = "room-" + str(k % 3)
        start = (k // 3) * 10
        bid = call(cal.book, room, start, start + 5)
        assert bid is not None
        call(hash, bid)
        assert bid not in ids
        ids.append(bid)
        assert call(cal.move, bid, start + 1, start + 4) is True
        assert call(cal.cancel, bid) is True
    for bid in ids:
        assert call(cal.cancel, bid) is False
        assert call(cal.move, bid, 0, 1) is False


def test_deterministic_model_traces(new_calendar):
    rooms = ["r0", "r1", "", "r2"]

    def run_trace(seed, steps):
        cal = new_calendar()
        model = {}
        used = set()
        all_bids = []

        def call(fn, *args):
            try:
                return fn(*args)
            except Exception:
                raise AssertionError("calendar method raised an unexpected exception")

        def must_ve(fn, *args):
            try:
                fn(*args)
            except ValueError:
                return
            except Exception:
                raise AssertionError("expected ValueError, got other exception")
            raise AssertionError("expected ValueError")

        def overlaps_except(room, s, e, skip):
            for key, (r, ms, me) in model.items():
                if key != skip and r == room and s < me and ms < e:
                    return True
            return False

        def verify_all():
            for room in rooms:
                got = call(cal.bookings, room)
                assert isinstance(got, list)
                expected = sorted(
                    [(ms, me, key) for key, (r, ms, me) in model.items() if r == room],
                    key=lambda item: item[0],
                )
                try:
                    same = got == expected
                except Exception:
                    raise AssertionError("bookings result comparison failed")
                assert same
                assert call(cal.bookings, room) is not got

        state = seed & 0x7FFFFFFF
        for step in range(steps):
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            op = (state >> 7) % 12
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            room = rooms[state % len(rooms)]
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            s = (state % 70) - 25
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            length = (state % 20) - 4
            e = s + length

            if op <= 3:
                if s >= e:
                    must_ve(cal.book, room, s, e)
                elif overlaps_except(room, s, e, None):
                    assert call(cal.book, room, s, e) is None
                else:
                    bid = call(cal.book, room, s, e)
                    assert bid is not None
                    call(hash, bid)
                    assert bid not in used
                    used.add(bid)
                    all_bids.append(bid)
                    model[bid] = (room, s, e)
            elif op <= 5:
                target = None
                if all_bids and step % 7 != 0:
                    state = (state * 1103515245 + 12345) & 0x7FFFFFFF
                    target = all_bids[state % len(all_bids)]
                expected = target in model
                if expected:
                    assert call(cal.cancel, target) is True
                    del model[target]
                else:
                    assert call(cal.cancel, target) is False
            elif op <= 8:
                target = None
                if all_bids and step % 5 != 0:
                    state = (state * 1103515245 + 12345) & 0x7FFFFFFF
                    target = all_bids[state % len(all_bids)]
                if s >= e:
                    must_ve(cal.move, target, s, e)
                elif target not in model:
                    assert call(cal.move, target, s, e) is False
                else:
                    mroom = model[target][0]
                    if overlaps_except(mroom, s, e, target):
                        assert call(cal.move, target, s, e) is False
                    else:
                        assert call(cal.move, target, s, e) is True
                        model[target] = (mroom, s, e)
            else:
                if s >= e:
                    must_ve(cal.is_free, room, s, e)
                else:
                    expected_free = not overlaps_except(room, s, e, None)
                    assert call(cal.is_free, room, s, e) is expected_free

            verify_all()
            for key, (mroom, ms, me) in list(model.items()):
                assert call(cal.is_free, mroom, ms, me) is False
            if step % 13 == 0:
                for room in rooms:
                    assert call(cal.is_free, room, -30, 60) is (
                        not overlaps_except(room, -30, 60, None)
                    )

    for seed in (1, 17, 12345, 987654321):
        run_trace(seed, 450)
