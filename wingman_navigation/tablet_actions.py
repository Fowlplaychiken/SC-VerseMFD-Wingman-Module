"""Fixed, model-free tablet actions through Wingman's public tool facade."""

import ast
import json
import re


_RADIO = "ScRadio"
_STATIONS_FIXED = {
    "station_the_base": "The Base",
    "station_hcn": "HCN Radio",
    "station_star_citizen": "Star Citizen Radio",
}
_TOOLS = {
    "play_default": (_RADIO, "sc_radio_play"),
    **{action: (_RADIO, "sc_radio_control") for action in (
        "pause", "resume", "stop", "previous", "skip", "mute", "unmute", "status"
    )},
    "quieter": (_RADIO, "sc_radio_volume"),
    "louder": (_RADIO, "sc_radio_volume"),
    "wilma_status": ("WailingWilma", "wilma_status"),
    "wilma_last": ("WailingWilma", "wilma_state"),
    "wilma_mute": ("WailingWilma", "wilma_mute"),
    "wilma_unmute": ("WailingWilma", "wilma_mute"),
    "timers_status": ("EnhancedTimers", "get_timer_status"),
    "timer_5": ("EnhancedTimers", "set_timer"),
    "timer_15": ("EnhancedTimers", "set_timer"),
    **{action: (_RADIO, "sc_radio_play") for action in _STATIONS_FIXED},
    "personal_playlist": (_RADIO, "sc_radio_play"),
    "chatter_status": ("RadioChatter", "radio_status"),
    "chatter_off": ("RadioChatter", "turn_off_radio"),
    "chatter_on": ("RadioChatter", "turn_on_radio"),
}
_PRESET = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}\Z", re.ASCII)
_STATIONS = re.compile(
    r"Stations: (.*)\.(?: Showing [0-9]+\u2013[0-9]+ of [0-9]+\. Next station offset: [0-9]+\.)?\Z"
)
_CONTROL_OK = {
    "pause": ("SC Radio paused.", "Radio: paused"),
    "resume": ("SC Radio resumed.", "Radio: resumed"),
    "stop": ("SC Radio stopped.", "Radio: stopped"),
    "mute": ("SC Radio muted.", "Radio: muted"),
    "unmute": ("SC Radio unmuted.", "Radio: unmuted"),
    "previous": ("Returned to the previous track.", "Radio: previous track"),
    "skip": ("Skipped to the next track.", "Radio: next track"),
}


def _preset_ok(preset):
    return type(preset) is str and preset == preset.strip() and bool(_PRESET.fullmatch(preset))


def _owned(wingman, owner, name):
    try:
        # The facade's source registry includes enabled tools of loaded skills,
        # even when the skill is not currently advertised to the model.
        source = wingman.tools.source(name)
        if source != owner:
            return False
        skills = getattr(wingman, "skills", None)
        return (skills is not None and skills.has(owner) is True) or wingman.tools.has(name) is True
    except (AttributeError, TypeError, RuntimeError):
        return False


def supported(wingman, preset: str = "", *, allow_chatter: bool = False) -> list[str]:
    """Return currently exposed actions. This never activates or invokes a skill."""
    actions = []
    for action, (owner, name) in _TOOLS.items():
        if not _owned(wingman, owner, name):
            continue
        if action == "play_default" and not (
            _preset_ok(preset) and _owned(wingman, _RADIO, "sc_radio_list")
        ):
            continue
        if action in _STATIONS_FIXED and not _owned(wingman, _RADIO, "sc_radio_list"):
            continue
        if action == "chatter_on" and allow_chatter is not True:
            continue
        if action in {"timer_5", "timer_15"} and not _owned(
            wingman, "EnhancedTimers", "get_timer_status"
        ):
            continue
        actions.append(action)
    return actions


async def _invoke(wingman, owner, name, arguments):
    # Recheck at each invocation because skills can be unloaded or replaced.
    if not _owned(wingman, owner, name):
        raise ValueError("unavailable")
    result = await wingman.tools.invoke(name, arguments)
    if getattr(result, "skill", None) != owner:
        raise ValueError("unverified")
    response = getattr(result, "response", None)
    if type(response) is not str or len(response) > 32768:
        raise ValueError("unverified")
    return response


def _timer_rows(response):
    # Wingman stringifies the list returned by get_timer_status. Never return rows.
    rows = ast.literal_eval(response)
    if type(rows) is not list or len(rows) > 9999 or not all(
        type(row) is dict and row.get("state") in {"pending", "missed", "awaiting", "confirmed"}
        for row in rows
    ):
        raise ValueError("unverified")
    return rows


def _last_warning(response):
    if response == "No warning spoken yet.":
        return "Wilma: no spoken warning"
    match = re.fullmatch(r"Last warning spoken, [0-9]+(?:\.[0-9]+)? s ago: (.+)\.", response)
    if match:
        line = match.group(1)
    elif response.startswith("Last warning. "):
        line = response[len("Last warning. "):]
    else:
        return "Wilma: warning recall unavailable"
    # Classify only known warning text. Never display the supplied line.
    for pattern, label in (
        (r"(?:Shields|Front shield|Rear shield|Left shield|Right shield) (?:down|depleted|critically low|low)\b", "shields"),
        (r"(?:Hull|Armor) (?:critically low|low)\b", "hull or armor"),
        (r"(?:Suit oxygen|Oxygen) (?:critically low|low|dangerously low)\b", "oxygen"),
        (r"(?:Hydrogen fuel|Quantum fuel|Fuel) (?:critically low|low)\b", "fuel"),
        (r"Life support offline\b", "life support"),
        (r"Blood loss detected\b", "blood loss"),
        (r"High pressure warning\b", "pressure"),
        (r"You are incapacitated\b", "incapacitation"),
        (r"Ship reports fire\b", "fire"),
    ):
        if re.match(pattern, line, re.IGNORECASE):
            return f"Wilma: last warning {label}"
    return "Wilma: last warning recorded"


async def dispatch(wingman, action: str, preset: str = "", *, allow_chatter: bool = False) -> str:
    """Run one allowlisted action and return only a bounded, fixed-format receipt."""
    if type(action) is not str or action not in _TOOLS:
        return "Action unavailable"
    owner, name = _TOOLS[action]
    if action == "chatter_on" and allow_chatter is not True:
        return "Chatter: enable in skill settings"
    try:
        if action in _STATIONS_FIXED:
            station = _STATIONS_FIXED[action]
            listing = await _invoke(wingman, _RADIO, "sc_radio_list", {"kind": "stations"})
            match = _STATIONS.fullmatch(listing)
            if not match or station not in match.group(1).split(", "):
                return "Radio: station unavailable"
            response = await _invoke(wingman, owner, name, {"kind": "station", "name": station})
            return "Radio: playing" if response.casefold() == f"Playing {station}.".casefold() else "Radio: play unconfirmed"

        if action == "personal_playlist":
            response = await _invoke(wingman, owner, name, {"kind": "playlist"})
            if response == "Playing Personal playlist.":
                return "Radio: playing personal playlist"
            if response == "No songs are selected. Choose tracks from Wingman's Audio Library.":
                return "Radio: no personal tracks selected"
            return "Radio: play unconfirmed"

        if action in {"chatter_status", "chatter_off", "chatter_on"}:
            response = await _invoke(wingman, owner, name, {})
            return {
                "Radio is on.": "Chatter: on",
                "Radio is off.": "Chatter: off",
                "Radio is now on.": "Chatter: on",
                "Radio is already on.": "Chatter: on",
                "Radio is now off.": "Chatter: off",
                "Radio is already off.": "Chatter: off",
            }.get(response, "Chatter: status unavailable")

        if action == "play_default":
            if not _preset_ok(preset):
                return "Radio: preset unavailable"
            listing = await _invoke(wingman, _RADIO, "sc_radio_list", {"kind": "stations"})
            match = _STATIONS.fullmatch(listing)
            if not match or preset not in match.group(1).split(", "):
                return "Radio: preset unavailable"
            response = await _invoke(wingman, owner, name, {"kind": "station", "name": preset})
            return "Radio: playing" if response.casefold() == f"Playing {preset}.".casefold() else "Radio: play unconfirmed"

        if action in _CONTROL_OK or action == "status":
            response = await _invoke(wingman, owner, name, {"action": action})
            if action in _CONTROL_OK:
                expected, receipt = _CONTROL_OK[action]
                if response == expected:
                    return receipt
                if response == "SC Radio is idle.":
                    return "Radio: idle"
                if response in {
                    "Next and previous are available for music collections.",
                    "This is the first track in your playlist.",
                    "This is the last track in your playlist.",
                }:
                    return "Radio: track change unavailable"
                return "Radio: action unconfirmed"
            if response == "SC Radio is idle.":
                return "Radio: idle"
            if response.startswith("Playing: "):
                return "Radio: playing"
            if response.startswith("Paused: "):
                return "Radio: paused"
            return "Radio: status unavailable"

        if action in {"quieter", "louder"}:
            response = await _invoke(wingman, owner, name, {"change": -10 if action == "quieter" else 10})
            match = re.fullmatch(r"SC Radio volume set to (100|[1-9]?[0-9])%\.", response)
            return f"Radio: volume {int(match.group(1))}%" if match else "Radio: volume unconfirmed"

        if action in {"timer_5", "timer_15"}:
            minutes = 5 if action == "timer_5" else 15
            message = f"Flight timer {minutes} minutes"
            rows = _timer_rows(await _invoke(wingman, "EnhancedTimers", "get_timer_status", {}))
            if any(row.get("what") == message and row["state"] in {"pending", "awaiting", "confirmed"}
                   for row in rows):
                return f"Timer: {minutes} minutes already active"
            response = await _invoke(wingman, owner, name, {
                "function_name": "remind_me", "function_arguments_json": json.dumps({"message": message}),
                "delay": minutes * 60,
            })
            if re.match(rf"Timer set with id [A-Za-z0-9]+\. Set for {minutes * 60} seconds from now\.", response):
                return f"Timer: {minutes} minutes set"
            return "Timer: creation unconfirmed"

        if action == "wilma_last":
            return _last_warning(await _invoke(wingman, owner, name, {"category": "last warning"}))

        if action in {"wilma_mute", "wilma_unmute"}:
            muted = action == "wilma_mute"
            response = await _invoke(wingman, owner, name, {"muted": muted})
            expected = "Wailing Wilma muted." if muted else "Wailing Wilma unmuted."
            return ("Wilma: muted" if muted else "Wilma: unmuted") if response == expected else "Wilma: change unconfirmed"

        response = await _invoke(wingman, owner, name, {})
        if action == "wilma_status":
            if response.startswith("Wailing Wilma: stopped;"):
                return "Wilma: stopped"
            if response.startswith("Wailing Wilma: watching;"):
                return "Wilma: watching"
            if response.startswith("Wailing Wilma: starting;"):
                return "Wilma: starting"
            return "Wilma: status unavailable"
        if action == "timers_status":
            return f"Timers: {len(_timer_rows(response))}"
    except (ValueError, TypeError, SyntaxError, RecursionError, AttributeError, RuntimeError):
        return "Action unavailable or unconfirmed"
    except Exception:
        # Provider failures may contain paths, titles or other private text.
        return "Action unavailable or unconfirmed"
    return "Action unavailable"
