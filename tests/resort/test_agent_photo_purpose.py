"""Photos and availability (owner, 2026-12-13, replaces 2026-11-26 "no dates -> the form first"): no dates -> photos at
once (only the room or stay the guest named, a stay: 4 sample photos; else the glimpses and one photo of each room type
or stay), then the reply asks for the dates; availability is never checked before the dates. Dates known -> purpose see
(photos, no availability check) or consider (THEIR dates checked: free -> 'also free' + label + photos, not free -> no
photos). A room is said free only when a tool returned it free this turn. FAKE LLM only."""

from __future__ import annotations

from dataclasses import replace

from test_agent_photos import PNG, STAY, block, checked, keys, photo_rows, pw, run  # noqa: F401  (pw is a fixture)
from test_bot import GUEST, world  # noqa: F401  (world is a fixture)
from test_kanthalloor_packages import CI, CO, setup as kanthalloor

from app.resort import packages
from app.resort import photos as ph
from app.resort.agent import guard
from app.resort.agent.state import Enquiry


def place_only(w):
    Enquiry(place=w.p1.id).save(w.repo, GUEST)


def test_no_dates_sends_the_glimpses_and_one_photo_of_each_room_then_asks_for_the_dates(pw):  # noqa: F811
    place_only(pw)
    result, items, _ = run(pw, "send_photos", {"kind": "default", "purpose": "see"})
    # the 3 general photos, then each room type's label with ONE of its photos; no form, no availability check
    assert keys(items) == ["photos:3", "room_label", "photos:1", "room_label", "photos:1"]
    facts = result["facts"]
    assert facts["dates_missing"] and facts["availability_checked"] is False and "form_lines" not in facts
    assert "to check availability" in result["note"] and "never say free" in result["note"].lower()


def test_no_dates_and_a_named_room_sends_only_that_rooms_photos(pw):  # noqa: F811
    place_only(pw)
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "Family Suite", "purpose": "see"})
    assert keys(items) == ["room_label", "photos:2"]  # no glimpses, no other room type
    assert "Family Suite" in next(text for key, text, _ in items if key == "room_label")
    assert result["facts"]["dates_missing"] and "form_lines" not in result["facts"]


def test_no_dates_and_tents_asked_send_4_sample_tent_photos_and_no_other_stay(pw):  # noqa: F811
    kanthalloor(pw)
    p = pw.repo.get_property(pw.p2.id)
    doc = packages.doc_of(p)
    tent, aframe = packages.stay_for(doc, "Tent"), packages.stay_for(doc, "A-Frame")
    tent["photos"] = [{"ref": ph.save_photo(PNG + b"tent" + bytes([i])), "caption": ""} for i in range(6)]
    aframe["photos"] = [{"ref": ph.save_photo(PNG + b"aframe"), "caption": ""}]
    pw.repo.save_property(replace(p, packages=doc))
    Enquiry(place=p.id).save(pw.repo, GUEST)
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "tent stay", "purpose": "see"})
    assert keys(items) == ["stay_label", "photos:4"]  # picked by photo id, in the dashboard's order
    assert result["facts"]["stays"] == ["Tent"] and result["facts"]["dates_missing"]


def test_dates_known_and_see_sends_photos_with_no_availability_check(pw):  # noqa: F811
    checked(pw)
    block(pw, pw.family, 3)  # the Family Suite is booked on their dates: 'see' still shows it
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "Family Suite", "purpose": "see"})
    assert keys(items) == ["room_label", "photos:2"] and result["facts"]["availability_checked"] is False
    assert "also_free" not in keys(items) and "room_not_free_for_your_dates" not in result["facts"]


def test_dates_known_consider_and_booked_is_not_free_with_no_photos(pw):  # noqa: F811
    checked(pw)
    block(pw, pw.family, 3)
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "Family Suite", "purpose": "consider"})
    assert keys(items) == [] and result["facts"]["room_not_free_for_your_dates"] == "Family Suite"


def test_dates_known_consider_and_free_says_also_free_then_label_and_photos(pw):  # noqa: F811
    checked(pw)
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "Family Suite", "purpose": "consider"})
    assert keys(items) == ["also_free", "room_label", "photos:2"]
    assert items[0][1] == "Yes, Family Suite is also free for your dates."


def test_a_free_claim_needs_a_free_room_from_a_tool_this_turn():
    no = guard.Sources(code="", guest="")
    assert guard.problems("Yes, the Family Suite is also free for your dates.", no)
    assert guard.problems("Sorry, the Family Suite is not free on your dates.", no)  # no tool checked: never a 'not free' claim
    assert guard.problems("Free parking is available.", no) == []  # not a room claim
    yes = guard.Sources(code="", guest="", free_now=True)
    assert guard.problems("Yes, the Family Suite is also free for your dates.", yes) == []


def kanth_dated(w, aframe_photos=6):
    """Kanthalloor with photos for both stays, and a guest who already gave dates (2 nights), 2 adults and chose the
    Tent: the live chat of 2026-12-15."""
    kanthalloor(w)
    p = w.repo.get_property(w.p2.id)
    doc = packages.doc_of(p)
    tent, aframe = packages.stay_for(doc, "Tent"), packages.stay_for(doc, "A-Frame")
    tent["photos"] = [{"ref": ph.save_photo(PNG + b"tent" + bytes([i])), "caption": ""} for i in range(2)]
    aframe["photos"] = [{"ref": ph.save_photo(PNG + b"aframe" + bytes([i])), "caption": ""} for i in range(aframe_photos)]
    w.repo.save_property(replace(p, packages=doc))
    Enquiry(place=p.id, check_in=CI, check_out=CO, adults=2, stay_type=tent["id"]).save(w.repo, GUEST)
    return doc


def test_dates_known_and_another_stay_asked_sends_that_stays_photos(pw):  # noqa: F811
    """Live, 2026-12-15: dates given and the Tent chosen, then 'show me A-Frame' got 'here are the A-Frame photos' and no
    photo at all (with dates, photos only knew room types). A per-person stay's photos never depend on the dates."""
    kanth_dated(pw)
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "A-Frame", "purpose": "consider"})
    assert keys(items) == ["stay_label", "photos:4"] and "A-Frame" in items[0][1]
    facts = result["facts"]
    assert facts["stays"] == ["A-Frame"] and facts["availability_checked"] is False and "dates_missing" not in facts
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "A-Frame", "purpose": "see"})
    assert keys(items) == ["stay_label", "photos:2"]  # asked again: the next photos of that stay
    result, items, _ = run(pw, "send_photos", {"kind": "room_type", "room_type": "A-Frame", "purpose": "see"})
    assert keys(items) == [] and result["facts"]["photos"] == 0 and result["facts"]["all_photos_already_sent"]
    assert "no photo went out" in result["note"].lower()  # so the reply never says 'here are the photos'


def test_a_stays_details_send_its_text_and_photos_with_its_rate_and_the_shared_itinerary(pw):  # noqa: F811
    """Live, 2026-12-15: 'Can u share A-frame details also' got only a rate. Code sends the owner's stay text and its
    photos; the result gives its rate for the guest's package and says the itinerary is the same for every stay."""
    doc = kanth_dated(pw)
    pkg = next(p for p in doc["packages"] if p["nights"] == 2)
    Enquiry(place=pw.p2.id, check_in=CI, check_out=CO, adults=2, stay_type=packages.stay_for(doc, "Tent")["id"],
            package_shown=pkg["id"]).save(pw.repo, GUEST)  # the Tent's package and itinerary went earlier
    result, items, _ = run(pw, "send_details", {"stay": "A-Frame"})
    assert keys(items) == [f"stay_details:{packages.stay_for(doc, 'A-Frame')['id']}", "photos:4"]
    assert items[0][1].startswith("*A-Frame*")
    facts = result["facts"]
    assert facts["rate_per_person"] == {"Package 2N": 3800} and facts["package"] == "Package 2N"
    assert facts["itinerary_already_sent_above"] and facts["itinerary_same_for_every_stay"]


def test_details_at_a_per_person_resort_send_its_photos_and_rates_never_a_false_all_sent(pw):  # noqa: F811
    """Live, 2026-12-15: 'can i get the details' at a per-person resort got "All the photos are sent above." with no
    photo at all (its photos are in the packages, not the general photos). Any per-person resort: one photo of each
    stay and each stay's rate per person; that line only once photos really went earlier in the chat."""
    doc = kanthalloor(pw)
    p = replace(pw.repo.get_property(pw.p2.id), intro="", photo_urls=[])
    pw.repo.save_property(p)
    Enquiry(place=p.id).save(pw.repo, GUEST)
    result, items, _ = run(pw, "send_details", {})  # nothing uploaded yet: no line claims photos
    assert keys(items) == [] and result["facts"]["no_photo_uploaded_yet"]
    assert "no photo went out" in result["note"].lower()
    for st in doc["stays"]:
        st["photos"] = [{"ref": ph.save_photo(PNG + st["name"].encode() + bytes([i])), "caption": ""} for i in range(2)]
    pw.repo.save_property(replace(p, packages=doc))
    result, items, _ = run(pw, "send_details", {})
    assert keys(items) == [f"stay_label:{st['id']}" if i % 2 == 0 else "photos:1"
                           for st in doc["stays"] for i in range(2)]
    facts = result["facts"]
    assert facts["stays_shown"] == ["Tent", "A-Frame"] and "all_already_sent" not in facts
    assert facts["rate_per_person"] == {"Tent": {"Package 1N": 1500, "Package 2N": 3400},
                                        "A-Frame": {"Package 1N": 2000, "Package 2N": 3800}}
    result, items, _ = run(pw, "send_details", {})  # asked again: the next photo of each stay, then the owner's line
    result, items, _ = run(pw, "send_details", {})
    assert keys(items) == ["all_photos_sent"] and result["facts"]["all_already_sent"]
