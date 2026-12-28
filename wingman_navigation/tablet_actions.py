"""Fixed, model-free tablet actions through Wingman's public tool facade."""

import ast
import json
import math
import re
import time
import unicodedata


_RADIO = "ScRadio"
_BROWSE = ("station_prev", "station_next")
TUNER = (*_BROWSE, "station_tune")
_STATIONS_FIXED = {
    "station_the_base": "The Base",
    "station_hcn": "HCN Radio",
    "station_star_citizen": "Star Citizen Radio",
}
_LEVELS = {f"level_{step}": step for step in (20, 40, 60, 80)}
VOLUME = ("quieter", "louder", "mute", "unmute", *_LEVELS)
_TOOLS = {
    **{action: (_RADIO, "sc_radio_volume") for action in _LEVELS},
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
    **{action: (_RADIO, "sc_radio_list") for action in _BROWSE},
    "station_tune": (_RADIO, "sc_radio_play"),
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


def supported(wingman, preset: str = "", *, allow_chatter: bool = False,
              allow_tuner: bool = False, allow_levels: bool = False) -> list[str]:
    """Return currently exposed actions. This never activates or invokes a skill."""
    actions = []
    for action, (owner, name) in _TOOLS.items():
        if action in _LEVELS and allow_levels is not True:
            continue
        if action in TUNER and (not allow_tuner or not _owned(wingman, _RADIO, "sc_radio_list")
                                or not _owned(wingman, _RADIO, "sc_radio_play")):
            continue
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


def panel_label(text, limit):
    """Bound a display label, preserving native station spelling and song tags."""
    if type(text) is not str or not 1 <= len(text) <= 100 or not text.isprintable() or text != text.strip():
        return None
    folded = unicodedata.normalize("NFKC", text)
    if not any(c.isalnum() for c in text) or re.search(
        r"[<>{}@=\\/]|://|www\.|(?:^|\s)\S+\.[a-z][a-z0-9-]+(?:\b|$)|\b[0-9a-f]{32,}\b|"
        r"\b(?:authorization|bearer|password|secret|token)\s*[: ]", folded, re.I
    ):
        return None
    text = unicodedata.normalize("NFC", text)
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _station_label(name, *, native=False):
    if native:
        return panel_label(name, 37)
    # Only the station name goes back to paired screens. Never fall back to
    # displaying a tool response, URL, path, track title or source identifier.
    if (type(name) is not str or not name or not name.isprintable() or name != name.strip()
            or len(name) > 100 or re.search(r"[<>:\\{}@=]|(?:^|\s)/\w|www\.|\b[0-9a-f]{32,}\b", name, re.I)):
        return None
    name = name.translate(str.maketrans({"–": "-", "—": "-", "’": "'"}))
    label = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().strip()
    if not re.search(r"[A-Za-z0-9]", label):
        return None
    return label if len(label) <= 37 else label[:34].rstrip() + "..."


async def _station_page(wingman, start):
    raw = await _invoke(wingman, _RADIO, "sc_radio_list", {
        "kind": "stations", "station_format": "json", "station_offset": start,
    })
    if raw.startswith("Stations: "):
        raise NotImplementedError
    page = json.loads(raw)
    if (type(page) is not dict or set(page) != {"v", "offset", "total", "names", "next_offset"}
            or type(page["v"]) is not int or page["v"] != 1
            or type(page["offset"]) is not int or page["offset"] != start):
        raise ValueError
    total, names, more = page["total"], page["names"], page["next_offset"]
    if (type(total) is not int or not 0 <= total <= 2**31 - 1 or (start and start >= total)
            or type(names) is not list or len(names) != min(total - start, 32)
            or any(type(name) is not str or not name for name in names)
            or len(set(name.casefold() for name in names)) != len(names)
            or (more is not None and type(more) is not int)
            or more != (start + 32 if total > start + 32 else None)):
        raise ValueError
    return total, names


class StationCursor:
    """Keep the selection on this one link. A tap carries no user-supplied name."""

    def __init__(self, clock=time.monotonic, *, native=False):
        self._clock = clock
        self._native = native
        self._selection = None

    def clear(self):
        self._selection = None

    async def handle(self, wingman, action):
        previous = self._selection
        self.clear()
        if previous:
            index, count, name, when = previous
            if not 0 <= self._clock() - when < 20:
                previous = None
        try:
            if action == "station_tune":
                if not previous or name is None:
                    return "Choose a station first"
                total, names = await _station_page(wingman, index // 32 * 32)
                if (total != count or names[index % 32] != name
                        or not 0 <= self._clock() - when < 20):
                    return "List changed. Choose again."
                reply = await _invoke(wingman, _RADIO, "sc_radio_play", {"kind": "station", "name": name})
                if (name == "Flight Mix" and
                        reply == "Choose MP3 or WAV tracks under SC Radio → Personal playlist, then play Flight Mix."):
                    return "Select songs in SC Radio's Personal playlist."
                return ("Playing: " + _station_label(name, native=self._native)
                        if reply == f"Playing {name}." else "Radio: play unconfirmed")
            if action not in _BROWSE:
                return "Action unavailable"
            if previous:
                index = (index + (1 if action == "station_next" else -1)) % count
                total, names = await _station_page(wingman, index // 32 * 32)
                if total != count:
                    return "List changed. Choose again."
            else:
                total, names = await _station_page(wingman, 0)
                if not total:
                    return "No stations configured"
                index = 0 if action == "station_next" else total - 1
                if index >= 32:
                    count, names = await _station_page(wingman, index // 32 * 32)
                    if count != total:
                        return "List changed. Choose again."
            name = names[index % 32]
            display = _station_label(name, native=self._native)
            # Continue browsing past a hidden label, but never let Tune play it.
            self._selection = (index, total, name if display else None, self._clock())
            return f"{index + 1}/{total}  {display}" if display else "Hidden name. Browse again."
        except NotImplementedError:
            return "Update SC Radio to 0.2.6"
        except Exception:
            return "Radio: play unconfirmed" if action == "station_tune" else "Station list unavailable"


def _timers_status(rows):
    message = f"Timers: {len(rows)}"
    seconds = [row.get("remaining_time_in_seconds") for row in rows if row["state"] == "pending"]
    valid = [value for value in seconds if type(value) in (int, float) and 0 <= value < 86400]
    if valid:
        remaining = math.ceil(min(valid))
        hours, rest = divmod(remaining, 3600)
        minutes, seconds = divmod(rest, 60)
        message += f"  Next {hours:02d}:{minutes:02d}:{seconds:02d}"
    return message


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
    if type(action) is not str or action not in _TOOLS or action in TUNER:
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

        if action in _LEVELS or action in {"quieter", "louder"}:
            target = _LEVELS.get(action)
            request = {"percent": target} if target is not None else {"change": -10 if action == "quieter" else 10}
            response = await _invoke(wingman, owner, name, request)
            match = re.fullmatch(r"SC Radio volume set to (100|[1-9]?[0-9])%\.", response)
            if not match or (target is not None and int(match.group(1)) != target):
                return "Radio: volume unconfirmed"
            return f"Radio: volume {int(match.group(1))}%"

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
            if response.startswith("Wailing Wilma: standby;"):
                return "Wilma: standby"
            if response.startswith("Wailing Wilma: stopped;"):
                return "Wilma: stopped"
            if response.startswith("Wailing Wilma: watching;"):
                return "Wilma: watching"
            if response.startswith("Wailing Wilma: starting;"):
                return "Wilma: starting"
            return "Wilma: status unavailable"
        if action == "timers_status":
            return _timers_status(_timer_rows(response))
    except (ValueError, TypeError, SyntaxError, RecursionError, AttributeError, RuntimeError):
        return "Action unavailable or unconfirmed"
    except Exception:
        # Provider failures may contain paths, titles or other private text.
        return "Action unavailable or unconfirmed"
    return "Action unavailable"
