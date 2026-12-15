"""Live chat, 2026-12-13 (Kanthalloor): after "Balance Payable … Booking Confirmed ✅" the guest wrote "ok" and got the old
stay question again ("Kanthalloor, 13 to 14 Dec for 5 adults: Tent or A-Frame? Please confirm the summary above").

Root cause: a paid PACKAGE booking (1) sent its confirmation straight to WhatsApp without logging it, so the AI never saw
it; (2) never ended the conversation (room bookings do: flow.end_conversation logs the restart mark), so the AI still saw
the unfinished booking talk; (3) was missing from GUEST RECORDS and my_bookings (room bookings only).

Payments use the fake Cashfree provider. FAKE LLM only."""

from __future__ import annotations

from app.resort import package_booking
from app.resort.agent import conversation
from app.resort.agent.prompt import chat_state, guest_records
from app.resort.agent.state import Enquiry
from app.resort.chat import RESTART_MARK
from app.resort.payments import PaymentEvent
from test_bot import GUEST, world  # noqa: F401  (fixture)
from test_kanthalloor_packages import call, prop
from test_package_payment_safety import TENT_ADVANCE, confirm, enquire, with_real_railway_and_staff


def paid(w) -> dict:
    with_real_railway_and_staff(w)
    enquire(w)  # Tent, 2 adults, 10 to 12 Nov: the summary goes
    confirm(w)  # the payment link goes
    pb = w.repo.list_package_bookings(prop(w).id)[0]
    assert package_booking.handle_event(
        w.bot, PaymentEvent("paid", pb["payment_link_id"], pb["id"], "pay_1", TENT_ADVANCE), w.clock.now()) == "paid"
    return w.repo.get_package_booking(pb["id"])


def test_the_paid_confirmation_is_logged_and_starts_a_new_conversation(world):
    w = world
    paid(w)
    rows = w.repo.list_chat(GUEST, limit=200)
    marks = [i for i, m in enumerate(rows) if m.text == RESTART_MARK]
    assert marks, "a paid package booking ends the conversation"
    after = rows[marks[-1] + 1:]
    assert len(after) == 1 and after[0].direction == "out" and "Booking Confirmed" in after[0].text
    # the AI's view of the chat is only the confirmation: the summary and the stay talk are before the mark
    current = conversation.current(w.bot, GUEST)
    assert [m.text for m in current] == [after[0].text]
    assert "Greeting already sent in this chat: yes" in chat_state(w.bot, GUEST)  # an 'ok' never gets the greeting
    enq = Enquiry.load(w.repo, GUEST)
    assert enq.closed_booking and enq.place is None and enq.check_in is None and enq.stay_type is None


def test_a_paid_package_is_in_the_guest_records_and_my_bookings(world):
    w = world
    pb = paid(w)
    records = guest_records(w.bot, GUEST, False)
    assert "PAID, confirmed" in records and pb["check_in"] in records and "Tent" in records
    result, _ = call(w, "my_bookings")
    rows = result["facts"]["bookings"]
    assert len(rows) == 1 and rows[0]["check_in"] == pb["check_in"] and rows[0]["stay"] == "Tent"
    assert rows[0]["adults"] == 2 and rows[0]["paid"] == TENT_ADVANCE
    assert "payment_link_open" not in rows[0]


def test_an_ok_after_payment_never_rebuilds_the_old_stay_from_the_chat(world):
    """The live bug: the AI rebuilt Kanthalloor and the old dates from the chat on a bare 'ok'. The old booking talk is
    now before the restart mark, so a place the guest did not write in this conversation is never taken."""
    w = world
    paid(w)
    result, sent = call(w, "update_enquiry", {"place": "Kanthalloor", "check_in": "2026-11-10", "check_out": "2026-11-12",
                                              "adults": 2}, said="ok")
    assert result["facts"].get("place_ignored") and "stay_asked" not in result["facts"]
    assert not any("stay" in key or key.startswith("package") for key, _, _ in sent)  # no stay question, no summary
    assert len(w.repo.list_package_bookings(prop(w).id)) == 1


def test_the_same_stay_asked_again_after_payment_is_already_confirmed(world):
    w = world
    pb = paid(w)
    result, sent = call(w, "update_enquiry", {"place": "Kanthalloor", "check_in": pb["check_in"],
                                              "check_out": pb["check_out"], "adults": 2},
                        said="kanthalloor 10 to 12 nov 2 people")
    assert result["facts"].get("already_paid") and "Your booking is already confirmed" in result["note"]
    assert not any("stay" in key or key.startswith("package") for key, _, _ in sent)  # no stay question, no summary, no link
    assert len(w.repo.list_package_bookings(prop(w).id)) == 1
