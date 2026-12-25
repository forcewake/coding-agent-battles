"""One correct booking calendar. See task.md for the contract."""


class Calendar:
    def __init__(self):
        self._active = {}  # id -> (room, start, end)
        self._last = 0

    @staticmethod
    def _check(start, end):
        if start >= end:
            raise ValueError("start must be before end")

    def _overlaps(self, room, start, end, ignore=None):
        return any(
            key != ignore and r == room and start < e and s < end
            for key, (r, s, e) in self._active.items()
        )

    def book(self, room, start, end):
        self._check(start, end)
        if self._overlaps(room, start, end):
            return None
        self._last += 1
        self._active[self._last] = (room, start, end)
        return self._last

    def cancel(self, booking_id):
        return self._active.pop(booking_id, None) is not None

    def move(self, booking_id, start, end):
        self._check(start, end)
        if booking_id not in self._active:
            return False
        room = self._active[booking_id][0]
        if self._overlaps(room, start, end, ignore=booking_id):
            return False
        self._active[booking_id] = (room, start, end)
        return True

    def is_free(self, room, start, end):
        self._check(start, end)
        return not self._overlaps(room, start, end)

    def bookings(self, room):
        return sorted((s, e, key) for key, (r, s, e) in self._active.items() if r == room)
