def test_boundaries_and_rooms(new_calendar):
    c = new_calendar()
    a = c.book('a', 10, 20)
    assert a is not None
    assert c.book('a', 10, 20) is None
    assert c.book('a', 9, 11) is None
    assert c.book('a', 19, 21) is None
    assert c.book('a', 11, 19) is None
    assert c.book('a', 9, 21) is None
    b = c.book('a', 0, 10)
    d = c.book('a', 20, 30)
    e = c.book('b', 10, 20)
    assert b is not None and d is not None and e is not None
    assert len({a, b, d, e}) == 4
    assert c.bookings('a') == [(0, 10, b), (10, 20, a), (20, 30, d)]
    assert c.bookings('b') == [(10, 20, e)]
    assert c.is_free('a', 30, 31)
    assert not c.is_free('a', 29, 31)
    assert c.is_free('c', 10, 20)
    copy = c.bookings('a')
    copy.clear()
    assert len(c.bookings('a')) == 3
    assert c.cancel(a) is True
    assert c.cancel(a) is False
    assert c.is_free('a', 10, 20)
    f = c.book('a', 10, 20)
    assert f is not None and f not in {a, b, d, e}


def test_move_and_invalid(new_calendar):
    c = new_calendar()
    a = c.book('x', 1, 4)
    b = c.book('x', 6, 9)
    assert a is not None and b is not None and a != b
    assert c.move(a, 2, 5) is True
    assert c.move(a, 5, 7) is False
    assert c.bookings('x') == [(2, 5, a), (6, 9, b)]
    assert c.move(a, 2, 5) is True
    assert c.move(a, 9, 12) is True
    assert c.bookings('x') == [(6, 9, b), (9, 12, a)]
    assert c.cancel(a) is True
    assert c.move(a, 20, 21) is False
    for start, end in [(3, 3), (4, 3)]:
        for action in ('book', 'move', 'free'):
            raised = False
            try:
                if action == 'book':
                    c.book('x', start, end)
                elif action == 'move':
                    c.move(a, start, end)
                else:
                    c.is_free('x', start, end)
            except ValueError:
                raised = True
            assert raised
            assert c.bookings('x') == [(6, 9, b)]


def test_sequences(new_calendar):
    c = new_calendar()
    active = {}
    used = set()
    cancelled = []
    seed = 41
    for step in range(500):
        seed = (seed * 1103515245 + 12345) % 2147483648
        op = seed % 5
        room = ('a', 'b', 'c')[(seed // 7) % 3]
        start = (seed // 19) % 25 - 12
        end = start + 1 + (seed // 37) % 7
        overlap = any(r == room and start < e and s < end for r, s, e in active.values())
        if op == 0:
            result = c.book(room, start, end)
            if overlap:
                assert result is None
            else:
                assert result is not None and result not in used
                used.add(result)
                active[result] = (room, start, end)
        elif op == 1:
            assert c.is_free(room, start, end) == (not overlap)
        elif op == 2 and active:
            key = list(active)[seed % len(active)]
            r, s, e = active[key]
            conflict = any(k != key and rr == r and start < ee and ss < end for k, (rr, ss, ee) in active.items())
            result = c.move(key, start, end)
            assert result == (not conflict)
            if not conflict:
                active[key] = (r, start, end)
        elif op == 3 and active:
            key = list(active)[seed % len(active)]
            assert c.cancel(key) is True
            del active[key]
            cancelled.append(key)
        elif op == 4 and cancelled:
            key = cancelled[seed % len(cancelled)]
            assert c.cancel(key) is False
            assert c.move(key, start, end) is False
        for r in ('a', 'b', 'c'):
            expected = sorted((s, e, k) for k, (rr, s, e) in active.items() if rr == r)
            assert c.bookings(r) == expected
