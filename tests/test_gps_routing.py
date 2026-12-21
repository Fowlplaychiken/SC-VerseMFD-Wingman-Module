"""Route synthetic pilot turns through the skill without launching an app or game."""

import asyncio
from runpy import run_module
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from test_direct import Commands
from test_main import HostSkill
from test_starmap import Tools


BOOKMARK = "https://verseguide.com/location/STANTON/IV#poi|example"
STATION = "Route request sent for CRU-L1 Ambitious Dream Station. The in-game route was not verified."


class RouteTools(Tools):
    """Wingman 3.2.16 plays an instant response before tools.invoke returns."""

    def __init__(self):
        super().__init__()
        self.instant_response = ""
        self.spoken = []

    async def invoke(self, name, arguments=None):
        result = await super().invoke(name, arguments)
        result.instant_response = self.instant_response
        result.label = None
        if result.instant_response:
            self.spoken.append(result.instant_response)
        return result


@pytest.fixture
def gps(monkeypatch):
    host = NS(Skill=HostSkill, tool=lambda **opts: lambda method: method)
    monkeypatch.setitem(sys.modules, "skills.skill_base", host)
    main = NS(**run_module("wingman_navigation.main"))
    pilot = NS(name="Scout", commands=Commands(), tools=RouteTools())
    pilot.skills = NS(has=lambda name: name == "SetRouteAI")
    skill = main.WingmanNavigation(None, None, pilot)
    options = {"bookmarks": "", "use_instant_navigation": True}
    skill.retrieve_custom_property_value = lambda name, errors: options.get(name)

    # Exercise the real bookmark resolver and page selection behind a fake OS.
    opened = []
    monkeypatch.setitem(main._open_page.__globals__, "os", NS(name="nt", startfile=opened.append))
    link = AsyncMock(side_effect=AssertionError("GPS routing needs no VerseMFD link"))
    monkeypatch.setattr(main.transport, "request", link)

    async def inline(fn, *args, **kwargs):
        assert fn is main._open_page
        return fn(*args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", inline)
    yield NS(skill=skill, pilot=pilot, tools=pilot.tools, options=options, opened=opened)
    link.assert_not_awaited()


async def offer(gps, phrase):
    await gps.skill.on_add_user_message(phrase)
    (entry,) = gps.pilot.commands.all()
    assert entry.instant_activation == [phrase]
    assert entry.respond == "speak"
    return entry.func, entry.actions[0].skill_action.parameters


async def instant(gps, phrase):
    callback, args = await offer(gps, phrase)
    speech = await callback(**args)
    if speech != ".":
        gps.tools.spoken.append(speech)
    assert not gps.pilot.commands.all()
    assert await callback(**args) == "."
    assert await gps.skill.get_prompt() is None
    assert (await gps.skill.navigation_tool())[1] == ""
    return speech


@pytest.mark.parametrize("supplier_speech", ["", "Sent once by SetRouteAI."])
def test_explicit_station_is_spoken_once_and_never_replayed(gps, supplier_speech):
    gps.tools.response = STATION
    gps.tools.instant_response = supplier_speech
    asyncio.run(instant(gps, "Scout, please set my G P S to CRU-L1."))
    assert gps.tools.calls == [("plot_route", {"destination": "cru-l1"})]
    assert gps.tools.spoken == [supplier_speech or "Route request sent. Check the Starmap."]
    assert gps.opened == []


def test_cockpit_with_no_source_cannot_delegate_a_starmap_route(gps):
    gps.pilot.sc_telemetry = NS(situation=lambda: None)
    assert "confirm the game source" in asyncio.run(instant(gps, "Set GPS to CRU-L1"))
    assert gps.tools.calls == gps.opened == []


def test_simulator_cannot_delegate_a_starmap_route(gps):
    gps.pilot.sc_gamelog = NS(environment="SIMULATOR")
    assert "cockpit simulator" in asyncio.run(instant(gps, "Set GPS to CRU-L1"))
    assert gps.tools.calls == gps.opened == []


@pytest.mark.parametrize("missing", ["skill", "owner", "facade"])
def test_absent_or_wrong_owner_falls_back_to_the_public_body_index(gps, missing):
    if missing == "skill":
        gps.pilot.skills.has = lambda name: False
    elif missing == "owner":
        gps.tools.owner = "OtherSkill"
    else:
        del gps.pilot.tools
    result = asyncio.run(instant(gps, "Set GPS to New Babbage"))
    assert gps.opened == ["https://verseguide.com/location/STANTON/IV"]
    assert "Select the destination" in result
    assert gps.tools.calls == []


@pytest.mark.parametrize("saved,expected,opened", [
    ("CRU-L1 = " + BOOKMARK, "Choose Directions", [BOOKMARK]),
    ("CRU-L1=" + BOOKMARK + "\n cru-l1 = " + BOOKMARK, "two entries", []),
    ("CRU-L1=https://example.invalid/unknown", "Check the location link", []),
])
def test_named_bookmarks_always_reserve_the_destination(gps, saved, expected, opened):
    gps.options["bookmarks"] = saved
    result = asyncio.run(instant(gps, "Set my GPS to CRU-L1"))
    assert expected in result and BOOKMARK not in result
    assert gps.opened == opened
    assert gps.tools.calls == []


@pytest.mark.parametrize("phrase", [
    "Set my VerseGuide GPS to New Babbage",
    "Set my GPS to New Babbage with VerseMFD",
    "Find New Babbage in VerseGuide",
])
def test_explicit_website_request_does_not_enter_the_game(gps, phrase):
    asyncio.run(instant(gps, phrase))
    assert gps.opened == ["https://verseguide.com/location/STANTON/IV"]
    assert gps.tools.calls == []


@pytest.mark.parametrize("phrase", [
    "CRU-L1", "Set my GPS", "Other pilot, set my GPS to CRU-L1",
    "Scout, don't set my GPS to CRU-L1", "Never set my GPS to New Babbage",
    "Set my GPS to CRU-L1 then cancel", "Set my GPS to CRU-L1 or Daymar",
    "Set my GPS to CRU-L1 no wait", "Set my GPS to CRU-L1 I mean Daymar",
    "Set my GPS to my mission", "Remind me to set my GPS to CRU-L1",
])
def test_only_the_addressed_pilots_explicit_single_order_can_route(gps, phrase):
    async def exercise():
        await gps.skill.on_add_user_message(phrase)
        assert not gps.pilot.commands.all()
        assert await gps.skill.get_prompt() is None
        assert (await gps.skill.navigation_tool("Set my GPS to CRU-L1"))[1] == ""
    asyncio.run(exercise())
    assert not gps.tools.calls and not gps.opened


def test_unexpected_supplier_after_invocation_does_not_open_an_alternate_route(gps):
    gps.tools.result_owner = "OtherSkill"
    gps.tools.response = "Route to New Babbage verified."
    result = asyncio.run(instant(gps, "Set my GPS to New Babbage"))
    assert result == "Route unconfirmed. Check the Starmap."
    assert gps.tools.calls == [("plot_route", {"destination": "new babbage"})]
    assert not gps.opened


def test_replaced_turn_cannot_plot_a_new_or_old_destination(gps):
    async def exercise():
        stale, args = await offer(gps, "Set my GPS to Daymar")
        active, new_args = await offer(gps, "Set my GPS to Orison")
        assert await stale(**args) == "."
        assert not gps.tools.calls
        assert await active(**new_args) == "Route verified."
    gps.tools.response = "Route to Orison verified."
    asyncio.run(exercise())
    assert gps.tools.calls == [("plot_route", {"destination": "orison"})]
    assert not gps.opened


def test_tool_only_uses_pilot_destination_and_does_not_retry_calibration(gps):
    gps.pilot.commands = None
    gps.tools.response = "Calibration is required. Focus Star Citizen and say 'calibrate starmap'."

    async def exercise():
        assert (await gps.skill.navigation_tool("Set my GPS to Daymar"))[1] == ""
        await gps.skill.on_add_user_message("Set my GPS to CRU-L1")
        assert "topic 'request'" in await gps.skill.get_prompt()
        text, speech = await gps.skill.navigation_tool("Daymar")
        assert text == speech == "Focus Star Citizen and say calibrate starmap."
        assert (await gps.skill.navigation_tool())[1] == ""
    asyncio.run(exercise())
    assert gps.tools.calls == [("plot_route", {"destination": "cru-l1"})]
    assert not gps.opened
