"""Several companions on one paid Kanthalloor booking, from the same number, the same stay and the same dates (owner,
2026-12-13: "he can have multiple bookings"). Before the fix the second companion matched the first companion's booking
(same phone, stay, dates and paid booking id), so it was handed the first companion's booking instead of its own.

Payments use the fake Cashfree provider (no real call). FAKE LLM only: the tools are called directly."""

from __future__ import annotations

from app.resort import package_booking
from app.resort.agent.state import Enquiry
from app.resort.payments import PaymentEvent
from test_bot import GUEST, world  # noqa: F401  (fixture)
from test_kanthalloor_packages import call, prop
from test_package_payment_safety import TENT_ADVANCE, confirm, enquire, with_real_railway_and_staff

COMPANION_ADVANCE = 1700  # 50 % of one Tent adult for 2 nights (3,400)


def pay(w, pb: dict, amount: int, payment_id: str) -> None:
    assert package_booking.handle_event(
        w.bot, PaymentEvent("paid", pb["payment_link_id"], pb["id"], payment_id, amount), w.clock.now()) == "paid"


def paid_guest(w) -> dict:
    """The guest booked the Tent for 2 adults and paid."""
    with_real_railway_and_staff(w)
    enquire(w)
    confirm(w)
    pb = w.repo.list_package_bookings(prop(w).id)[0]
    pay(w, pb, TENT_ADVANCE, "pay_1")
    return w.repo.get_package_booking(pb["id"])


def add_companion(w, name: str, mobile: str) -> dict:
    """'One more friend is coming': a separate Tent for 1 adult, then the friend's name and number. The new booking."""
    before = {b["id"] for b in w.repo.list_package_bookings(prop(w).id)}
    call(w, "update_enquiry", {"companion": True, "adults": 1, "stay_type": "Tent"})
    call(w, "update_enquiry", {"companion": True, "adults": 1, "stay_type": "Tent", "companion_separate": True})
    res, _ = call(w, "confirm_package", {"guest_name": name, "mobile": mobile})
    assert res.get("ok"), res
    new = [b for b in w.repo.list_package_bookings(prop(w).id) if b["id"] not in before]
    assert len(new) == 1, f"expected one new booking for {name}, got {len(new)}"
    return new[0]


def test_a_second_companion_on_the_same_stay_and_dates_gets_its_own_booking(world):
    w = world
    own = paid_guest(w)
    first = add_companion(w, "Ravi", "+919000000003")
    pay(w, first, COMPANION_ADVANCE, "pay_2")

    second = add_companion(w, "Manu", "+919000000004")

    assert second["id"] not in (own["id"], first["id"])
    assert second["status"] == "hold" and second["payment_link_id"] and second["adults"] == 1
    assert second["advance"] == COMPANION_ADVANCE and second["guest_name"] == "Manu"
    # both companions belong to the guest's own paid booking, each with its own key
    assert first["companion_of"].startswith(own["id"] + "/") and second["companion_of"].startswith(own["id"] + "/")
    assert first["companion_of"] != second["companion_of"]
    # the paid bookings are untouched
    for pb in (own, w.repo.get_package_booking(first["id"])):
        after = w.repo.get_package_booking(pb["id"])
        assert after["status"] == "paid" and after["adults"] == pb["adults"] and after["units"] == pb["units"]
        assert after["payment_link_id"] == pb["payment_link_id"]


def test_three_companions_make_three_bookings_and_each_takes_its_own_tent(world):
    w = world
    own = paid_guest(w)
    companions = []
    for n, name in enumerate(("Ravi", "Manu", "Anu"), start=2):
        pb = add_companion(w, name, f"+91900000000{n + 1}")
        pay(w, pb, COMPANION_ADVANCE, f"pay_{n}")
        companions.append(w.repo.get_package_booking(pb["id"]))

    paid = [b for b in w.repo.list_package_bookings(prop(w).id) if b["status"] == "paid"]
    assert len(paid) == 4 and {b["phone"] for b in paid} == {GUEST}
    units = [u for b in paid for u in b["units"]]
    assert len(units) == len(set(units)) == 4  # no tent given twice
    assert len({c["companion_of"] for c in companions}) == 3
    assert all(c["companion_of"].split("/")[0] == own["id"] for c in companions)


def test_an_older_companion_record_without_its_own_id_keeps_the_paid_booking_id():
    """A companion enquiry saved before this change (no companion_id) still finds its own booking."""
    old = Enquiry.from_dict({"companion_of": "PB-abc123", "adults": 1})
    assert old.companion_id is None and old.companion_key() == "PB-abc123"
    new = Enquiry.from_dict({"companion_of": "PB-abc123", "companion_id": "CP-1a2b3c", "adults": 1})
    assert new.companion_key() == "PB-abc123/CP-1a2b3c"
    assert Enquiry.from_dict(new.to_dict()).companion_id == "CP-1a2b3c"
    assert Enquiry().companion_key() is None
