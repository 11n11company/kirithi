"""Live chat 2026-12-15 (English guest, Alleppey, 3 adults in one room):
1. "bed cost extra ??" / "extra charge??" -> "The extra bed charge isn't shown yet": the tools never gave the rate.
2. "remove bed, i will adjust" -> the owner's 'rooms available' text came in Manglish: the AI passed language=manglish
   for a plainly English message. A clearly English / Manglish message now wins over the AI's label. FAKE LLM only."""

from __future__ import annotations

from test_agent_turn import STAY, go, texts
from test_bot import GUEST, answer, tool, world  # noqa: F401  (world is a fixture)

from app.resort.agent import language
from app.resort.agent.language import clear_style
from app.resort.i18n import t

THREE = {**STAY, "adults": 3, "rooms": 1}


def test_get_price_gives_the_extra_bed_rate(world):
    res, _ = go(world, "Alleppey 10 nov to 12 nov 3 persons 1 room", tool("update_enquiry", **THREE, language="en"),
                answer("Do you need an extra bed?"))
    assert res.calls[0]["result"]["facts"]["extra_bed_per_night"] == 500  # asked with the rate in hand
    world.clock.advance(minutes=1)
    res, _ = go(world, "bed cost extra ??", tool("get_price", language="en"), answer("₹500 per extra bed per night."))
    assert res.calls[0]["result"]["facts"]["extra_bed_per_night"] == 500
    assert "₹500 per extra bed per night." in res.reply  # the guard lets the tool's amount through


def test_an_english_message_gets_english_owner_texts_whatever_language_the_ai_passes(world):
    w = world
    go(w, "Alleppey 10 nov to 12 nov 3 persons 1 room", tool("update_enquiry", **THREE, language="en"),
       answer("Do you need an extra bed?"), live=True)
    w.clock.advance(minutes=1)
    go(w, "yes", tool("update_enquiry", **THREE, extra_beds=1, language="en"), answer("Noted."), live=True)
    w.clock.advance(minutes=1)
    res, box = go(w, "remove bed, i will adjust", tool("update_enquiry", **THREE, extra_beds=0, language="manglish"),
                  answer("Ok. Extra bed removed."), live=True)
    sent = " ".join(texts(box).values())
    assert t("rooms_ok", "en").split("\n")[0][:20] in sent or "available" in sent
    assert "ningalude" not in sent and "aanu" not in sent
    assert world.repo.get_state(GUEST)[language.STATE_KEY]["style"] == "en"


def test_only_a_clear_message_overrules_the_ai():
    assert clear_style("remove bed, i will adjust", "manglish") == "en"
    assert clear_style("room venam", "en") == "manglish"
    for neutral in ("ok", "yes", "Alleppey", "2 adults", "Rahul 9847011111"):
        assert clear_style(neutral, "manglish") == "manglish" and clear_style(neutral, "en") == "en"
    assert clear_style("room venum", "tanglish") == "tanglish"  # tanglish / hinglish are never overruled
