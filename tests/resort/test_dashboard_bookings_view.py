"""Owner, 2026-12-13: the bookings list opens on Confirmed (the All tab shows every booking), has day and week filters on
the stay dates, and the calendar marks each day: fully booked (green), partly booked (light green), waiting for payment
(red), free (plain)."""

from __future__ import annotations

import re
from datetime import timedelta

from app.resort.dashboard import routes
from app.resort.dashboard.deps import BASE, now_utc
from app.resort.dashboard.routes import today_ist
from test_dashboard import booking, env, login  # noqa: F401  (pytest fixture)


def add(repo, prop, rt, *, day, name, status="paid", nights=2, rooms=1):
    b = booking(prop, rt, day=day, rooms=rooms, status=status)
    b.guest_name, b.check_out = name, b.check_in + timedelta(days=nights)
    repo.create_hold(b, now_utc())
    return b


def test_the_list_opens_on_confirmed_and_all_shows_every_booking(env):
    repo, app, (p1, p2, rt1, rt2) = env
    add(repo, p1, rt1, day=5, name="Confirmedguest")
    add(repo, p2, rt2, day=6, name="Holdguest", status="hold")
    client, _ = login(app)

    default = client.get(f"{BASE}/bookings").text
    assert "Confirmedguest" in default and "Holdguest" not in default
    assert re.search(r'class="on">Confirmed', default)  # the Confirmed tab is the one shown
    assert f'{BASE}/bookings/export.csv?' in default and "status=paid" in default  # the export follows the tab

    every = client.get(f"{BASE}/bookings?status=all").text
    assert "Confirmedguest" in every and "Holdguest" in every
    assert re.search(r'class="on">All', every)
    assert "Holdguest" in client.get(f"{BASE}/bookings?status=hold").text
    assert "Holdguest" in client.get(f"{BASE}/bookings/export.csv?status=all").text
    assert "Holdguest" not in client.get(f"{BASE}/bookings/export.csv?status=paid").text


def test_day_and_week_filters_keep_stays_that_overlap_them(env):
    repo, app, (p1, p2, rt1, rt2) = env
    today = today_ist()
    monday = today - timedelta(days=today.weekday())
    add(repo, p2, rt2, day=(monday - today).days, name="Thisweek", nights=1)  # Monday this week, 1 night
    add(repo, p2, rt2, day=(monday - today).days + 8, name="Nextweek", nights=1)  # Tuesday next week
    add(repo, p1, rt1, day=0, name="Todayguest", nights=1)
    client, _ = login(app)

    week = client.get(f"{BASE}/bookings?status=all&period=week").text
    assert "Thisweek" in week and "Nextweek" not in week
    nxt = client.get(f"{BASE}/bookings?status=all&period=next_week").text
    assert "Nextweek" in nxt and "Thisweek" not in nxt
    assert "Todayguest" in client.get(f"{BASE}/bookings?status=all&period=today").text
    assert "Todayguest" not in client.get(f"{BASE}/bookings?status=all&period=tomorrow").text
    picked = client.get(f"{BASE}/bookings?status=all&week_of={(monday + timedelta(days=10)).isoformat()}").text
    assert "Nextweek" in picked and "Thisweek" not in picked  # any day of a week picks that Monday to Sunday
    day = client.get(f"{BASE}/bookings?status=all&date={(monday + timedelta(days=8)).isoformat()}").text
    assert "Nextweek" in day and "Thisweek" not in day
    # the chips keep the status tab and the status tabs keep the chip
    assert "status=all&amp;period=week" in week or "status=all&period=week" in week
    assert "period=week" in re.search(r'href="[^"]*status=paid[^"]*"', week).group(0)


def test_the_calendar_marks_full_partly_booked_waiting_and_free_days(env):
    repo, app, (p1, p2, rt1, rt2) = env
    assert routes._day_state(0, 0, 0, 0) == "none"
    assert routes._day_state(2, 0, 1, 1) == "hold" and routes._day_state(1, 0, 1, 0) == "hold"
    assert routes._day_state(1, 1, 0, 0) == "full" and routes._day_state(2, 1, 0, 1) == "busy"
    assert routes._day_state(2, 0, 0, 2) == "free"

    full = add(repo, p1, rt1, day=10, name="Fullguest", nights=1)  # Deluxe has 1 room: that night is full
    client, _ = login(app)
    month = full.check_in.strftime("%Y-%m")
    page = client.get(f"{BASE}/calendar?property_id={p1.id}&month={month}").text

    def state(day):
        m = re.search(r'class="cal-day s-(\w+)[^"]*" href="[^"]*" data-date="' + day.isoformat() + '"', page)
        return m.group(1) if m else None

    assert state(full.check_in) == "full"
    assert state(full.check_in + timedelta(days=1)) == "free"
    assert "Fully booked" in page and "Waiting for payment" in page and "Partly booked" in page
    assert "status=all&amp;property_id" in page or "status=all&property_id" in page  # a day shows all its bookings
