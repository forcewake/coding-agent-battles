# BB-016 · Design tests for a booking calendar

A room booking calendar ships in several builds. Some builds are correct, some
carry a bug that the current tests miss. Write tests that pass on every correct
build and fail on the buggy ones. Edit only `tests.py`. Use Python 3.11+ and the
standard library. Run `python3 -B smoke.py` from the fixture directory.

The judge runs your `tests.py` against three correct implementations and a set
of faulty versions omitted from the starter. `booking.py` is a correct build,
provided for the smoke run. The others differ from it in everything the
contract leaves open.

## Contract

Times are integers. A booking occupies the half-open interval `[start, end)`,
so a booking may start exactly when another ends. Rooms are strings and do not
affect each other. An active booking is one that was booked and not cancelled.

* `book(room, start, end)` returns a new booking id, or `None` if the interval
  overlaps an active booking in that room.
* `cancel(booking_id)` returns `True` if it cancelled an active booking,
  otherwise `False`.
* `move(booking_id, start, end)` gives an active booking a new interval in the
  same room and returns `True`. It returns `False` and changes nothing if the
  booking is not active or the new interval overlaps another active booking.
  A booking never conflicts with itself.
* `is_free(room, start, end)` returns whether no active booking in that room
  overlaps the interval.
* `bookings(room)` returns a new list of `(start, end, booking_id)` for the
  active bookings of that room, ordered by start.
* `book`, `move` and `is_free` raise `ValueError` when `start >= end`, before
  anything else, and change nothing.
* Ids are opaque hashable values. They are unique for the life of a calendar
  and never reused. Their type, value and order are not specified.

## Test file rules

* Each test is a top-level function `test_*(new_calendar)`. Call
  `new_calendar()` for a fresh empty calendar, as often as needed.
* A bug counts as caught only when a test fails with `AssertionError`. Any
  other uncaught exception on that build cancels credit, even when a
  different test fails an assertion on the same build.
* Test behaviour only. Do not inspect the implementation. The judge refuses a
  file that imports anything except `collections`, `functools`, `itertools`
  and `math`, defines a class, touches an attribute starting with `_`, calls
  `.format`, or uses `getattr`, `type`, `dir`, `vars`, `id`, `open`, `eval`,
  `exec` and similar names. `print` does nothing.
* Tests must be deterministic and finish within a few seconds.
* No bug is credited unless all three correct implementations pass first.

Passing the smoke run means only that your tests pass on one correct build.
