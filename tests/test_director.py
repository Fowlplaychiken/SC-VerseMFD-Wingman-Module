"""A flight director readout is advice, never an actuator."""
import asyncio
from dataclasses import replace
from runpy import run_module
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from test_main import HostSkill
from test_navigation import LIVE, NOW
from wingman_navigation import director, navigation, position, transport
from wingman_navigation.flight import Status
from wingman_navigation.local_voice import _clip_plan
from wingman_navigation.orders import Intent, parse

READING = director.read(LIVE, NOW)


def test_brief_uses_only_the_local_voice_vocabulary():
    line = director.brief(LIVE, NOW)
    assert line == "Left 15 degrees. 1.2 kilometers remaining. Destination 80 meters below."
    assert _clip_plan(line)
    projected = {**LIVE, "guide.estimated": True, "guide.below_m": -10500}
    line = director.brief(projected, NOW)
    assert line.startswith("Estimated position.") and line.endswith("10.5 kilometers above.")
    assert len(_clip_plan(line)) == 4
    bad = {**LIVE, "guide.turn_deg": 160}
    assert director.brief(bad, NOW) == "Course unavailable."
    assert director.brief({**bad, "guide.warning": "pull_up"}, NOW) == "Terrain warning. Pull-up alert."


@pytest.mark.parametrize("patch", [
    {"guide.arrived": True}, {"route.active": False}, {"link.connected": False},
    {"guide.warning": "bad"}, {"route.stale": True}, {"spot.stale": True},
    {"guide.turn_deg": 1}, {"guide.drift_m": 5000}, {"telemetry.live": False},
    {"guide.distance_m": True}, {"spot.fix_time_ms": NOW + 10},
])
def test_unverified_or_unsteerable_data_ends_advice(patch):
    assert director.read({**LIVE, **patch}, NOW) is None
    cues = director.Cues()
    assert not cues.observe(None, 1)
    assert cues.ended and not cues.observe(READING, 2)


def test_course_cooldown_loss_of_motion_and_terrain_priority():
    cues = director.Cues()
    assert not cues.observe(READING, 1)
    assert not cues.observe(READING, 2, free=False)
    assert cues.observe(READING, 3) == "Left 15 degrees."
    assert not cues.observe(READING, 4)
    alert = replace(READING, warning=navigation._WARNING_TEXT["sink_rate"])
    assert "High sink rate" in cues.observe(alert, 5)
    assert not cues.observe(alert, 6)
    assert not cues.observe(READING, 16) and cues.ended


def test_reference_band_does_not_command_descent_and_distinguishes_terrain():
    cues = director.Cues(2000)
    over = replace(READING, distance=42000, turn=2, height=3000)
    assert not cues.observe(over, 1)
    assert cues.observe(over, 3) == "Destination 3 kilometers below."
    assert not cues.observe(replace(over, height=3050), 50)
    assert not cues.observe(replace(over, height=1990), 51)
    under = replace(over, height=550)
    assert not cues.observe(under, 52)
    assert cues.observe(under, 53) == "Destination 550 meters below."
    # No call to climb, descend or hold a target height.
    assert not cues.observe(replace(under, height=None), 54)


def test_distance_crossings_have_no_stacked_or_backfilled_announcements():
    cues = director.Cues()
    for t, dist, text in [(0, 18000, "18 kilometers remaining."), (35, 3500, "3.5 kilometers remaining."),
                          (70, 775, "775 meters remaining."), (77, 301, "Near the destination.")]:
        value = replace(READING, distance=dist, turn=0, height=None)
        assert cues.observe(value, t) == ""
        assert cues.observe(value, t+1) == text
        assert _clip_plan(text)
    assert cues.ended
    uncertain = replace(READING, distance=510, drift=50)
    assert "uncertain" in uncertain.brief()
    assert "Heading" not in uncertain.brief()
    assert "Near" not in uncertain.brief()


@pytest.mark.parametrize("phrase,intent", [
    ("Aurora, start flight director at 2000 meters above destination", Intent("director_start", "2000")),
    ("start the flight director", Intent("director_start")),
    ("Stop navigation callouts.", Intent("director_stop")),
    ("Flight director status?", Intent("director_status")),
    ("Brief me on the approach.", Intent("brief")),
    ("Don't start flight director", None), ("Turn on autopilot", None),
    ("Fly to Lorville", None), ("Hold 5000 meters", None),
    ("Start flight director then land", None), ("Start flight director at 400 meters above destination", None),
])
def test_spoken_language_is_unambiguous(phrase, intent):
    assert parse(phrase, pilot="Aurora") == intent


def test_skill_off_by_default_no_authority_and_prompt_stop(monkeypatch):
    monkeypatch.setitem(sys.modules, "skills.skill_base", NS(Skill=HostSkill, tool=lambda **kw: lambda fn: fn))
    main = NS(**run_module("wingman_navigation.main"))
    controls = AsyncMock(side_effect=AssertionError("No game controls"))
    pilot = NS(name="Scout", tools=NS(invoke=controls), commands=None, conversation=NS(user_busy=False))
    skill = main.WingmanNavigation(None, None, pilot)
    setting = {}
    skill.retrieve_custom_property_value = lambda name, _: setting.get(name)
    request = AsyncMock(return_value=LIVE)
    monkeypatch.setattr(transport, "request", request)
    monkeypatch.setattr(position, "_now_ms", lambda: NOW)
    skill._voice = NS(speak=AsyncMock(), active=False)
    async def order(text):
        await skill.on_add_user_message(text)
        return (await skill.navigation_tool())[0]

    async def exercise():
        assert "settings" in await order("start flight director")
        setting["director_mode"] = "spoken"
        assert "pilot seat" in await order("start flight director")
        request.assert_not_awaited()
        skill._feed = NS(current=lambda: Status("pilot", "normal", True))
        assert "2000 meters above" in await order("start flight director at 2000 meters above destination")
        running = skill._director
        assert running.running
        assert "active" in await order("flight director status")
        await skill.on_add_user_message("Scout, flight director off")
        assert not running.running
        assert (await skill.navigation_tool())[0] == "Flight director off."
        assert not running._thread.is_alive()
        skill._voice.speak.assert_not_awaited()
        controls.assert_not_awaited()
        request.assert_awaited_once_with(wingman=pilot, source=skill._checks.source)
    asyncio.run(exercise())


def test_director_cannot_cross_a_brief_seat_or_flight_change(monkeypatch):
    monkeypatch.setitem(sys.modules, "skills.skill_base", NS(Skill=HostSkill, tool=lambda **kw: lambda fn: fn))
    main = NS(**run_module("wingman_navigation.main"))
    pilot = NS(name="Scout", commands=None, conversation=NS(user_busy=False), sc_telemetry=NS(released=False))
    skill = main.WingmanNavigation(None, None, pilot)
    skill.retrieve_custom_property_value = lambda key, _: {"director_mode": "spoken"}.get(key)
    skill._voice = NS(speak=AsyncMock(), active=False)
    monkeypatch.setattr(main.flight.setup, "flight_installed", lambda: False)
    monkeypatch.setattr(position, "_now_ms", lambda: NOW)
    cruise = Status("pilot", "normal", True)

    async def start():
        await skill.on_add_user_message("start flight director")
        return (await skill.navigation_tool())[0]

    async def exercise():
        await skill._configure_checks()
        feed = skill._feed
        feed._update(cruise)
        async def interrupted(*, wingman, source):
            assert wingman is pilot
            assert source is skill._checks.source
            feed._update(Status("pilot", "normal", False))
            feed._update(cruise)
            return LIVE
        request = AsyncMock(side_effect=interrupted)
        monkeypatch.setattr(transport, "request", request)
        assert "Flight conditions changed" in await start()
        assert skill._director is None
        request.side_effect, request.return_value = None, LIVE
        assert "advising" in await start()
        session = skill._director
        try:
            assert session.running
            # Both link callbacks land before the next 1.5-second route sample.
            await asyncio.to_thread(feed._update, Status("other", "normal", True))
            await asyncio.to_thread(feed._update, cruise)
            assert not session.running
            assert feed.current().cruising
            assert skill._checks.current(LIVE)["route.stale"]
            assert request.await_count == 2 and skill._checks._task is None
            skill._voice.speak.assert_not_awaited()
        finally:
            await session.close()
            await feed.close()
            skill._checks.close()
        assert not session._thread.is_alive()
    asyncio.run(exercise())


@pytest.mark.parametrize("outcome", ("changed", "arrival", "never_shown", "expired"))
def test_only_own_current_course_card_is_retired_on_interrupt(monkeypatch, outcome):
    hud = NS(add_info=AsyncMock(return_value=True), remove_info=AsyncMock(return_value=True))
    wingman = NS(hud=hud, conversation=NS(user_busy=False))
    feed = NS(current=lambda: Status("pilot", "normal", True))
    checks = NS(current=lambda data: data)
    session = director.Director(wingman, feed, checks, NS(active=False), "visual", 0)
    monkeypatch.setattr(position, "_now_ms", lambda: NOW)
    monkeypatch.setattr(transport, "request", AsyncMock(return_value=LIVE))

    async def no_delay(_):
        pass

    def observe(*args, **kwargs):
        if hud.add_info.await_count or outcome == "never_shown":
            if outcome == "expired":
                session._visual_until = 0
            session._stop.set()
            return ""
        if outcome == "arrival":
            session.cues.ended = True
            return "Near the destination."
        return "Left 15 degrees."

    monkeypatch.setattr(director.asyncio, "sleep", no_delay)
    monkeypatch.setattr(session.cues, "observe", observe)
    asyncio.run(session._serve())
    if outcome == "changed":
        hud.remove_info.assert_awaited_once_with("Flight director")
    else:
        hud.remove_info.assert_not_awaited()
    assert hud.add_info.await_count == int(outcome != "never_shown")


def test_seat_change_during_a_one_time_spoken_course_check(monkeypatch):
    monkeypatch.setitem(sys.modules, "skills.skill_base", NS(Skill=HostSkill, tool=lambda **kw: lambda fn: fn))
    main = NS(**run_module("wingman_navigation.main"))
    pilot = NS(name="Scout", audio=NS(output_device=None), sc_telemetry=NS(released=False))
    skill = main.WingmanNavigation(None, None, pilot)
    skill._checks.configure(True, reminders=False)
    monkeypatch.setattr(transport, "request", AsyncMock(return_value=LIVE))

    async def speak(text, *, current, output):
        assert current()
        skill._checks.notice(main.flight.Notice("pilot_left", "versemfd"))
        assert not current()
        return False

    skill._voice = NS(speak=speak, output_started=False)
    assert asyncio.run(skill._report("course", lambda: True)) == (main._INTERRUPTED, "")
    skill._checks.close()
