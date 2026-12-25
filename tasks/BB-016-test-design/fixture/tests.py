"""Starter tests. They are wrong and far too weak. Replace them."""


def test_first_booking_gets_id_one(new_calendar):
    cal = new_calendar()
    assert cal.book("atlas", 9, 10) == 1


def test_back_to_back_bookings_are_refused(new_calendar):
    cal = new_calendar()
    cal.book("atlas", 9, 10)
    assert cal.book("atlas", 10, 11) is None
