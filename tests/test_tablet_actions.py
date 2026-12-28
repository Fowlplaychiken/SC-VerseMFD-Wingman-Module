"""Exercise only fake Wingman facades; no host, player or device is contacted."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from wingman_navigation.tablet_actions import StationCursor, dispatch, supported


class Tools:
    def __init__(self):
        self.owners = {
            "sc_radio_list": "ScRadio", "sc_radio_play": "ScRadio",
            "sc_radio_control": "ScRadio", "sc_radio_volume": "ScRadio",
            "wilma_status": "WailingWilma", "get_timer_status": "EnhancedTimers",
            "wilma_state": "WailingWilma", "wilma_mute": "WailingWilma",
            "set_timer": "EnhancedTimers",
            "radio_status": "RadioChatter", "turn_off_radio": "RadioChatter",
            "turn_on_radio": "RadioChatter",
        }
        self.active = set()
        self.calls = []
        self.replies = {}
        self.result_owner = None

    def has(self, name):
        return name in self.active

    def source(self, name):
        return self.owners.get(name)

    async def invoke(self, name, args):
        self.calls.append((name, args))
        reply = self.replies[name]
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(response=reply, skill=self.result_owner or self.source(name))


@pytest.fixture
def host():
    tools = Tools()
    skills = SimpleNamespace(has=lambda name: name in {"ScRadio", "WailingWilma", "EnhancedTimers", "RadioChatter"})
    return SimpleNamespace(tools=tools, skills=skills)


def run(host, action, preset=""):
    return asyncio.run(dispatch(host, action, preset))


def test_discoverable_enabled_tools_and_owner_collision(host):
    # Wingman can invoke registered tools before model activation.
    assert not host.tools.has("sc_radio_control")
    assert "pause" in supported(host)
    assert "play_default" not in supported(host)
    assert "play_default" in supported(host, "The Base")
    assert not host.tools.calls
    host.tools.owners["sc_radio_control"] = "OtherSkill"
    assert "pause" not in supported(host)
    assert run(host, "pause") == "Action unavailable or unconfirmed"
    assert not host.tools.calls


def _directory(names, offset=0):
    return json.dumps({"v": 1, "offset": offset, "total": len(names),
                       "names": names[offset:offset + 32],
                       "next_offset": offset + 32 if offset + 32 < len(names) else None})


def test_flight_mix_empty_hint_never_relays_untrusted_errors(host):
    cursor = StationCursor(native=True)
    host.tools.replies["sc_radio_list"] = _directory(["Flight Mix"])
    for response, message in (
        ("Choose MP3 or WAV tracks under SC Radio → Personal playlist, then play Flight Mix.",
         "Select songs in SC Radio's Personal playlist."),
        ("Playing Flight Mix.", "Playing: Flight Mix"),
        ("private file or server error", "Radio: play unconfirmed"),
    ):
        host.tools.replies["sc_radio_play"] = response
        assert asyncio.run(cursor.handle(host, "station_next")) == "1/1  Flight Mix"
        assert asyncio.run(cursor.handle(host, "station_tune")) == message


def test_tuning_is_exact_and_single_use_across_pages(host):
    names = [f"Station {i}" for i in range(32)] + ["Signal, Radio"]
    host.tools.invoke = _catalog_method(host, names)
    cursor = StationCursor()
    assert "station_next" not in supported(host)
    assert "station_next" in supported(host, allow_tuner=True)
    assert asyncio.run(cursor.handle(host, "station_prev")) == "33/33  Signal, Radio"
    assert len(host.tools.calls) == 2
    assert all(tool == "sc_radio_list" for tool, _ in host.tools.calls)
    assert asyncio.run(cursor.handle(host, "station_next")) == "1/33  Station 0"
    assert asyncio.run(cursor.handle(host, "station_prev")) == "33/33  Signal, Radio"
    assert asyncio.run(cursor.handle(host, "station_tune")) == "Playing: Signal, Radio"
    assert host.tools.calls[-1] == ("sc_radio_play", {"kind": "station", "name": "Signal, Radio"})
    assert asyncio.run(cursor.handle(host, "station_tune")) == "Choose a station first"
    assert sum(tool == "sc_radio_play" for tool, _ in host.tools.calls) == 1
    host.tools.owners.pop("sc_radio_play")
    assert "station_next" not in supported(host, allow_tuner=True)


def _catalog_method(host, names):
    async def invoke(tool, args):
        host.tools.calls.append((tool, args))
        if tool == "sc_radio_list":
            assert args["kind"] == "stations" and args["station_format"] == "json"
            return SimpleNamespace(skill="ScRadio", response=_directory(names, args["station_offset"]))
        return SimpleNamespace(skill="ScRadio", response=f"Playing {args['name']}.")
    return invoke


def test_selection_rechecks_age_name_and_owner_and_never_trusts_a_path(host):
    now = [2]
    cursor = StationCursor(clock=lambda: now[0])
    names = ["Local", "https://private.example", "Fly"]
    host.tools.invoke = _catalog_method(host, names)
    def tap(action):
        return asyncio.run(cursor.handle(host, "station_" + action))
    assert tap("next") == "1/3  Local"
    names[0] = "Changed"
    assert "List changed" in tap("tune")
    assert tap("next") == "1/3  Changed"
    assert tap("next") == "Hidden name. Browse again."
    assert "Choose" in tap("tune")
    assert tap("next") == "1/3  Changed"
    now[0] += 20
    assert "Choose" in tap("tune")
    tap("next")
    host.tools.owners["sc_radio_play"] = "Other"
    assert "unconfirmed" in tap("tune")
    assert all(tool == "sc_radio_list" for tool, _ in host.tools.calls)


@pytest.mark.parametrize("response", [
    "Stations: First, Second.", "{}", "[]", _directory(["Same", "same"]),
    _directory(["Alpha"]).replace('"total": 1', '"total": true'),
    _directory(["Alpha"]).replace('"offset": 0', '"offset": 1'),
    _directory(["Alpha"]).replace("null", "false"),
])
def test_invalid_or_previous_station_format_never_tunes(host, response):
    host.tools.replies["sc_radio_list"] = response
    cursor = StationCursor()
    message = asyncio.run(cursor.handle(host, "station_next"))
    assert message == ("Update SC Radio to 0.2.6" if response.startswith("Stations: ") else "Station list unavailable")
    assert asyncio.run(cursor.handle(host, "station_tune")) == "Choose a station first"
    assert len(host.tools.calls) == 1


def test_timer_receipt_exposes_only_nearest_valid_pending_time(host):
    host.tools.replies["get_timer_status"] = repr([
        {"state": "pending", "remaining_time_in_seconds": seconds, "what": "private"}
        for seconds in [True, -1, 80, 64.1]
    ] + [{"state": "missed", "remaining_time_in_seconds": 0}])
    assert run(host, "timers_status") == "Timers: 5  Next 00:01:05"


@pytest.mark.parametrize("preset", ["https://example.com", "C:\\secret", " A", "A\nB", "", "x" * 41, "a,b"])
def test_invalid_preset_never_invoked(host, preset):
    assert "play_default" not in supported(host, preset)
    assert run(host, "play_default", preset) == "Radio: preset unavailable"
    assert not host.tools.calls


def test_play_verifies_named_station_and_does_not_return_name(host):
    host.tools.replies.update(sc_radio_list="Stations: The Base, HCN Radio.", sc_radio_play="Playing The Base.")
    assert run(host, "play_default", "The Base") == "Radio: playing"
    assert host.tools.calls == [
        ("sc_radio_list", {"kind": "stations"}),
        ("sc_radio_play", {"kind": "station", "name": "The Base"}),
    ]
    host.tools.calls.clear()
    assert run(host, "play_default", "Missing") == "Radio: preset unavailable"
    assert len(host.tools.calls) == 1


@pytest.mark.parametrize("action,reply,expected", [
    ("pause", "SC Radio paused.", "Radio: paused"),
    ("resume", "SC Radio resumed.", "Radio: resumed"),
    ("stop", "SC Radio stopped.", "Radio: stopped"),
    ("previous", "Returned to the previous track.", "Radio: previous track"),
    ("skip", "Skipped to the next track.", "Radio: next track"),
    ("mute", "SC Radio muted.", "Radio: muted"),
    ("unmute", "SC Radio unmuted.", "Radio: unmuted"),
    ("status", "Playing: PRIVATE TITLE.", "Radio: playing"),
    ("status", "Paused: PRIVATE TITLE.", "Radio: paused"),
    ("status", "SC Radio is idle.", "Radio: idle"),
])
def test_control_receipts(host, action, reply, expected):
    host.tools.replies["sc_radio_control"] = reply
    assert run(host, action) == expected
    assert host.tools.calls == [("sc_radio_control", {"action": action})]


def test_fixed_level_steps_require_new_controls_and_exact_confirmation(host):
    for level in (20, 40, 60, 80):
        action = f"level_{level}"
        assert action not in supported(host, allow_tuner=True)
        assert action in supported(host, allow_levels=True)
        host.tools.replies["sc_radio_volume"] = f"SC Radio volume set to {level}%."
        assert run(host, action) == f"Radio: volume {level}%"
        assert host.tools.calls[-1] == ("sc_radio_volume", {"percent": level})
    assert run(host, "level_20") == "Radio: volume unconfirmed"
    for action in ("level_100", "level_-10", "level_23", "level_40/80"):
        assert run(host, action) == "Action unavailable"
    assert len(host.tools.calls) == 5
    host.tools.owners["sc_radio_volume"] = "Other"
    assert "level_20" not in supported(host, allow_levels=True)


def test_volume_wilma_and_private_timer_rows(host):
    host.tools.replies.update(sc_radio_volume="SC Radio volume set to 35%.",
                              wilma_status="Wailing Wilma: watching; private reading: SECRET.",
                              get_timer_status="[{'state': 'pending', 'what': 'PRIVATE'}, {'state': 'missed'}]")
    assert run(host, "quieter") == "Radio: volume 35%"
    assert run(host, "louder") == "Radio: volume 35%"
    assert host.tools.calls[:2] == [("sc_radio_volume", {"change": -10}), ("sc_radio_volume", {"change": 10})]
    assert run(host, "wilma_status") == "Wilma: watching"
    host.tools.replies["wilma_status"] = "Wailing Wilma: standby; screen reader off; private."
    assert run(host, "wilma_status") == "Wilma: standby"
    assert run(host, "timers_status") == "Timers: 2"
    host.tools.replies["get_timer_status"] = "__import__('os').system('bad')"
    assert run(host, "timers_status") == "Action unavailable or unconfirmed"


def test_unknown_errors_and_owner_change_never_leak(host):
    host.tools.replies["sc_radio_control"] = RuntimeError("PRIVATE PATH")
    assert run(host, "status") == "Action unavailable or unconfirmed"
    host.tools.replies["sc_radio_control"] = "Playing: PRIVATE."
    host.tools.result_owner = "OtherSkill"
    assert run(host, "status") == "Action unavailable or unconfirmed"
    assert run(host, "wilma_start") == "Action unavailable"
    assert len(host.tools.calls) == 2


def test_missing_skill_and_tool_fail_closed(host):
    host.skills.has = lambda _: False
    assert supported(host) == []
    assert run(host, "status") == "Action unavailable or unconfirmed"
    assert not host.tools.calls
    host.tools.active.add("sc_radio_control")
    assert "status" in supported(host)
    host.tools.owners.pop("sc_radio_control")
    assert "status" not in supported(host)


@pytest.mark.parametrize("minutes", [5, 15])
def test_flight_timer_only_reminds_and_avoids_active_duplicate(host, minutes):
    action = f"timer_{minutes}"
    host.tools.replies["get_timer_status"] = "[]"
    host.tools.replies["set_timer"] = f"Timer set with id abc123. Set for {minutes * 60} seconds from now.\n\nPRIVATE"
    assert action in supported(host)
    assert run(host, action) == f"Timer: {minutes} minutes set"
    name, args = host.tools.calls[-1]
    assert name == "set_timer" and args["function_name"] == "remind_me"
    assert args["delay"] == minutes * 60
    assert args["function_arguments_json"] == '{"message": "Flight timer %s minutes"}' % minutes
    host.tools.calls.clear()
    host.tools.replies["get_timer_status"] = repr([{"state": "pending", "what": f"Flight timer {minutes} minutes"}])
    assert run(host, action) == f"Timer: {minutes} minutes already active"
    assert host.tools.calls == [("get_timer_status", {})]


def test_wilma_recall_and_session_mute(host):
    host.tools.replies["wilma_state"] = "Last warning spoken, 3.2 s ago: Shields critically low (5%)."
    assert run(host, "wilma_last") == "Wilma: last warning shields"
    assert host.tools.calls[-1] == ("wilma_state", {"category": "last warning"})
    host.tools.replies["wilma_state"] = "No warning spoken yet."
    assert run(host, "wilma_last") == "Wilma: no spoken warning"
    host.tools.replies["wilma_state"] = "Last warning. PRIVATE TITLE."
    assert run(host, "wilma_last") == "Wilma: last warning recorded"
    host.tools.replies["wilma_mute"] = "Wailing Wilma muted."
    assert run(host, "wilma_mute") == "Wilma: muted"
    assert host.tools.calls[-1] == ("wilma_mute", {"muted": True})
    host.tools.replies["wilma_mute"] = "Wailing Wilma unmuted."
    assert run(host, "wilma_unmute") == "Wilma: unmuted"
    assert host.tools.calls[-1] == ("wilma_mute", {"muted": False})


def test_timer_requires_status_and_never_sets_on_bad_read(host):
    host.tools.replies["get_timer_status"] = "PRIVATE malformed"
    assert run(host, "timer_5") == "Action unavailable or unconfirmed"
    assert host.tools.calls == [("get_timer_status", {})]
    host.tools.owners.pop("get_timer_status")
    assert "timer_5" not in supported(host)


@pytest.mark.parametrize("action,station", [
    ("station_the_base", "The Base"), ("station_hcn", "HCN Radio"),
    ("station_star_citizen", "Star Citizen Radio"),
])
def test_fixed_stations_require_current_owned_listing(host, action, station):
    host.tools.replies.update(sc_radio_list="Stations: The Base, HCN Radio, Star Citizen Radio.",
                              sc_radio_play=f"Playing {station}.")
    assert action in supported(host)
    assert run(host, action, "https://untrusted.invalid") == "Radio: playing"
    assert host.tools.calls == [("sc_radio_list", {"kind": "stations"}),
                                ("sc_radio_play", {"kind": "station", "name": station})]
    host.tools.calls.clear()
    host.tools.replies["sc_radio_list"] = "Stations: Other."
    assert run(host, action) == "Radio: station unavailable"
    assert host.tools.calls == [("sc_radio_list", {"kind": "stations"})]


def test_personal_playlist_is_explicit_and_never_accepts_a_path(host):
    host.tools.replies["sc_radio_play"] = "Playing Personal playlist."
    assert run(host, "personal_playlist", "PRIVATE") == "Radio: playing personal playlist"
    assert host.tools.calls == [("sc_radio_play", {"kind": "playlist"})]
    host.tools.replies["sc_radio_play"] = "No songs are selected. Choose tracks from Wingman's Audio Library."
    assert run(host, "personal_playlist") == "Radio: no personal tracks selected"
    host.tools.replies["sc_radio_play"] = "PRIVATE"
    assert run(host, "personal_playlist") == "Radio: play unconfirmed"


@pytest.mark.parametrize("action,tool,reply,receipt", [
    ("chatter_status", "radio_status", "Radio is off.", "Chatter: off"),
    ("chatter_off", "turn_off_radio", "Radio is now off.", "Chatter: off"),
    ("chatter_on", "turn_on_radio", "Radio is now on.", "Chatter: on"),
])
def test_chatter_requires_separate_opt_in_for_on(host, action, tool, reply, receipt):
    host.tools.replies[tool] = reply
    assert "chatter_on" not in supported(host)
    assert "chatter_on" in supported(host, allow_chatter=True)
    assert asyncio.run(dispatch(host, action, allow_chatter=True)) == receipt
    assert host.tools.calls == [(tool, {})]
    host.tools.calls.clear()
    if action == "chatter_on":
        assert run(host, action) == "Chatter: enable in skill settings"
        assert not host.tools.calls
    host.tools.owners[tool] = "OtherSkill"
    assert action not in supported(host, allow_chatter=True)
    assert asyncio.run(dispatch(host, action, allow_chatter=True)) == "Action unavailable or unconfirmed"
    assert not host.tools.calls

def test_console_browses_native_custom_names_and_tunes_the_exact_not_truncated_label(host):
    stations = ["Étoile FM 93.1", "星間通信局", "High Orbit " * 4 + "FM", "me@private.example"]
    host.tools.invoke = _catalog_method(host, stations)
    cursor = StationCursor(native=True)
    def tap(action):
        return asyncio.run(cursor.handle(host, "station_" + action))
    assert tap("next") == "1/4  Étoile FM 93.1"
    assert tap("next") == "2/4  星間通信局"
    assert tap("next").endswith("…")
    assert tap("tune").startswith("Playing: High Orbit")
    assert host.tools.calls[-1] == ("sc_radio_play", {"kind": "station", "name": stations[2]})
    assert tap("prev") == "Hidden name. Browse again."
    assert tap("tune") == "Choose a station first"
