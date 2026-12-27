"""Offline contracts for the assistant. No game, speakers, network or display required."""

import asyncio
from runpy import run_module
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from test_direct import Commands
from test_main import HostSkill
from wingman_navigation import local_voice, orders, panel_reports as reports


def ship():
    return {
        "player": {"locomotion": "seated", "crew_role": "pilot"},
        "derived": {"player_down": False, "in_jump": False, "radar_valid": True},
        "vehicle": {
            "instance_id": "fixture", "type": "spaceship", "gear": "deployed", "landed": False,
            "instruments": {"altitude": 920, "radar_altitude": 18.5, "radar_altitude_sent": True,
                            "vertical_speed": -2.2},
            "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_ALIGNING", "spool_ratio": 1,
                               "calibration_ratio": 0.42},
            "power_sent": True,
            "power": {"powerplants": True, "engines": True, "weapons": False, "shield_generators": True},
        },
    }


def assert_plan(text):
    assert len(text) <= 240
    vocabulary = set(local_voice.prepared_voice_fragments())
    assert all(set(keys) <= vocabulary for _, keys in local_voice._clip_plan(text))


@pytest.mark.parametrize("words,topic,expected", [
    ("Read my landing radar", "landing", "Gear deployed. Radar height 18.5 meters. Descending at 2.2 meters per second."),
    ("Check the quantum suite", "quantum", "Quantum alignment. Spool 100 percent. Calibration 42 percent."),
    ("Read the power panel", "power", "Power plant on. Engines on. Weapons off. Shield generators on."),
    ("Check VerseMFD power pips", "power", "Power plant on. Engines on. Weapons off. Shield generators on."),
])
def test_panel_questions(words, topic, expected):
    assert orders.parse("Scout, " + words + ", please.", pilot="Scout") == orders.Intent("panel", topic)
    reading = reports.read(topic, ship())
    assert reading.text == expected
    assert_plan(reading.text)


@pytest.mark.parametrize("words", [
    "do not read the power panel", "put power into shields", "increase my power pips",
    "read the quantum suite then jump", "how do I read the landing radar", "turn off the engines",
    "read the landing radar and raise gear", "read quantum suite tomorrow", "landing check",
])
def test_no_compound_command_or_wilma_takeover(words):
    assert orders.parse(words) is None


def test_missing_or_contradictory_fields_cannot_invent_a_reading():
    for wrong in (None, {}, False, {"vehicle": "bad"}):
        assert reports.read("landing", wrong) is None
    for changes in ({"crew_role": "gunner"}, {"locomotion": "on_foot"}):
        data = ship()
        data["player"].update(changes)
        assert all(reports.read(item, data) is None for item in ("landing", "quantum", "power"))
    for changes in ({"radar_valid": False}, {"player_down": True}, {"in_jump": True}):
        data = ship()
        data["derived"].update(changes)
        assert reports.read("landing", data) is None
    for height in (True, 0, -1, None, float("nan"), float("inf"), 920, 1e30):
        data = ship()
        data["vehicle"]["instruments"]["radar_altitude"] = height
        assert reports.read("landing", data) is None
    data = ship()
    vehicle = data["vehicle"]
    vehicle["instruments"]["vertical_speed"] = 0
    assert reports.read("landing", data).text.endswith("18.5 meters.")
    vehicle["landed"] = True
    assert reports.read("landing", data).text == "Landed. Gear deployed."
    vehicle["power_sent"] = False
    assert reports.read("power", data) is None
    vehicle["power_sent"] = True
    vehicle["power"]["weapons"] = "off"
    assert reports.read("power", data) is None


def test_jump_uses_only_the_reported_leg_and_no_destination_or_percentage_guess():
    data = ship()
    data["derived"]["in_jump"] = True
    travel = {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "eta_seconds": 89.86,
              "remaining_distance_m": 16564811626.89, "destination": {"display_name": "untrusted"}}
    data["vehicle"]["quantum_travel"] = travel
    reading = reports.read("quantum", data)
    assert reading.text == "In quantum. Estimated arrival in 1 minute 30 seconds. 16.6 million kilometers remaining."
    assert_plan(reading.text)
    for eta in (None, True, -10, 0, float("nan"), 100000000):
        travel.update(eta_seconds=eta, remaining_distance_m=-3)
        assert reports.read("quantum", data).text == "In quantum."
    data["derived"]["in_jump"] = False
    assert reports.read("quantum", data) is None
    travel.update(state="QUANTUM_TRAVEL_STATE_ALIGNING", spool_ratio=4, calibration_ratio=True)
    assert reports.read("quantum", data).text == "Quantum alignment."
    travel["state"] = "UNTRUSTED"
    assert reports.read("quantum", data) is None


def test_drive_can_be_spooling_while_the_phase_still_says_idle():
    data = ship()
    travel = data["vehicle"]["quantum_travel"]
    travel.update(state="QUANTUM_TRAVEL_STATE_IDLE", spool_ratio=0.999)
    reading = reports.read("quantum", data)
    assert reading.text == "Quantum preparation. Spool 99 percent. Calibration 42 percent."
    assert_plan(reading.text)
    travel.pop("calibration_ratio")
    travel["spool_ratio"] = 1
    assert reports.read("quantum", data).text == "Quantum preparation. Spool 100 percent."
    travel["spool_ratio"] = 0.002
    assert reports.read("quantum", data).text == "Quantum drive idle."
    travel.update(state="QUANTUM_TRAVEL_STATE_COOLDOWN", spool_ratio=0.7)
    assert reports.read("quantum", data).text == "Quantum drive cooling down."


def test_real_entry_points_gate_speech_and_return_no_live_values(monkeypatch):
    monkeypatch.setitem(sys.modules, "skills.skill_base",
                        NS(Skill=HostSkill, tool=lambda **kw: lambda f: f))
    main = NS(**run_module("wingman_navigation.main"))
    state = ship()
    reader = NS(available=True, released=True, live=True, answering=True, state=lambda: state)
    actor = NS(sc_telemetry=reader, commands=Commands(), name="Scout", audio=NS(output_device=2))
    skill = main.WingmanNavigation(None, None, actor)
    remote = AsyncMock(side_effect=AssertionError("No cross-app request for an instrument"))
    monkeypatch.setattr(main.transport, "request", remote)
    skill._voice = NS(speak=AsyncMock(return_value=True), output_started=False)

    async def exercise():
        await skill.on_add_user_message("Scout, read the landing radar")
        (cmd,) = actor.commands.all()
        assert await cmd.func(**cmd.actions[0].skill_action.parameters) == "."
        assert "18.5 meters" in skill._voice.speak.await_args.args[0]
        assert not actor.commands.all()
        assert (await skill.navigation_tool())[1] == ""
        await skill.on_add_user_message("Read the power panel")
        assert await skill.navigation_tool("eta") == (main._DELIVERED, "")
        assert skill._voice.speak.await_args.kwargs["output"] == 2
        valid = skill._voice.speak.await_args.kwargs["current"]
        assert valid()
        reader.live = False
        assert not valid()
        await skill.on_add_user_message("Check quantum suite")
        assert (await skill.navigation_tool())[0] != main._DELIVERED
        reader.live = True
        reader.available = False
        await skill.on_add_user_message("Read landing radar")
        assert (await skill.navigation_tool())[0] != main._DELIVERED
        reader.available = True
        actor.sc_gamelog = NS(environment="SIMULATOR")
        await skill.on_add_user_message("Read the power panel")
        assert (await skill.navigation_tool())[0] == main.SIMULATOR_PAUSED
        assert skill._voice.speak.await_count == 2

    asyncio.run(exercise())
    remote.assert_not_awaited()
