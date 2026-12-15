"""Live bug 2026-12-15: after a paid Kanthalloor package the guest asked "When to come there"; the AI saw no booking
(GUEST RECORDS and my_bookings listed room bookings only), offered to check dates and "Yes" started a new booking.
Package bookings are now in both."""

from __future__ import annotations

from app.resort import package_booking
from app.resort.agent.prompt import SYSTEM, guest_records
from app.resort.payments import PaymentEvent
from test_bot import GUEST, world  # noqa: F401  (fixture)
from test_kanthalloor_packages import call, prop
from test_package_payment_safety import TENT_ADVANCE, confirm, enquire, with_real_railway_and_staff


def _paid_package(w):
    with_real_railway_and_staff(w)
    enquire(w)
    confirm(w)
    pb = w.repo.list_package_bookings(prop(w).id)[0]
    package_booking.handle_event(w.bot, PaymentEvent("paid", pb["payment_link_id"], pb["id"], "pay_1", TENT_ADVANCE),
                                 w.clock.now())
    return w.repo.get_package_booking(pb["id"])


def test_my_bookings_lists_a_paid_package_booking(world):
    pb = _paid_package(world)
    result, _ = call(world, "my_bookings", {}, said="When to come there")
    rows = result["facts"]["bookings"]
    pkg = next(r for r in rows if r.get("package"))
    assert pkg["stay"] == "Tent" and pkg["check_in"] == pb["check_in"] and pkg["paid"] == TENT_ADVANCE
    assert pkg["balance_at_property"] == pb["total"] - TENT_ADVANCE
    assert "PB-" not in str(rows) and "http" not in str(rows)  # never a booking id or a link


def test_guest_records_show_the_paid_package_not_a_first_time_guest(world):
    pb = _paid_package(world)
    block = guest_records(world.bot, GUEST, fresh=False)
    assert f"{pb['check_in']} to {pb['check_out']}" in block and "Tent" in block
    assert "first-time guest" not in block and "No confirmed booking" not in block


def test_no_package_booking_leaves_the_records_as_they_were(world):
    block = guest_records(world.bot, GUEST, fresh=False)
    assert "package" not in block


def test_prompt_says_a_booked_guest_is_not_offered_a_new_booking():
    text = " ".join(SYSTEM.split())
    assert "when to come" in text and "never offer a new one unasked" in text
