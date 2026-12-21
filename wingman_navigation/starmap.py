"""One explicit player destination through the enabled SetRouteAI v3 tool.

The caller owns player-request provenance and serialization. No destination or
supplier response is returned to the caller. SetRouteAI owns its input sequence.
"""

import re


_OWNER = "SetRouteAI"
_TOOL = "plot_route"
_DESTINATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{0,62}[A-Za-z0-9]\Z", re.ASCII)
_RESERVED = frozenset(("mission", "missions"))
_UNCONFIRMED = "Route unconfirmed. Check the Starmap."
_MISMATCH = "Route may differ. Check the Starmap."
_UNAVAILABLE = "SetRouteAI is unavailable."
_CLIPBOARD_NOTICE = " Some clipboard content couldn't be kept."


def available(wingman) -> bool:
    """Check the loaded owner without activating a skill or invoking a tool."""
    try:
        return (wingman.skills.has(_OWNER) is True
                and wingman.tools.source(_TOOL) == _OWNER)
    except Exception:
        return False


def _destination(value):
    if type(value) is not str or len(value) > 64 or value != value.strip():
        return None
    if not _DESTINATION.fullmatch(value) or "  " in value:
        return None
    words = re.findall(r"[a-z0-9]+", value.casefold())
    if not words or _RESERVED.intersection(words):
        return None
    # Only a literal destination is accepted, never a request or tool command.
    if words[0] in {"plot", "route", "navigate", "take", "set", "fly", "cancel", "calibrate"}:
        return None
    return value


def _name_parts(value):
    return re.findall(r"[a-z0-9]+", value.casefold())


def _same_name(requested, returned):
    a, b = _name_parts(requested), _name_parts(returned)
    def separate_numbers(parts):
        return re.findall(r"[a-z]+|[0-9]+", " ".join(parts))

    if a == b or separate_numbers(a) == separate_numbers(b):
        return True
    # SetRouteAI expands station codes, e.g. CRU L1 to CRU-L1 Ambitious Dream Station.
    return (len(a) == 2 and a[0] in {"cru", "hur", "mic", "arc"}
            and re.fullmatch(r"l[1-5]", a[1]) is not None and b[:2] == a)


def _receipt(response, destination):
    if type(response) is not str or len(response) > 2048:
        return _UNCONFIRMED
    if response.endswith(_CLIPBOARD_NOTICE):
        return "Check clipboard and Starmap."
    if response.startswith(("Calibration is required.", "Calibration is unreadable;",
                            "Calibration is missing or belongs to another display",
                            "Calibration points are invalid.")):
        return "Focus Star Citizen and say calibrate starmap."
    if response.startswith("Stopped: Star Citizen lost foreground focus."):
        return "Focus Star Citizen and try again."
    if response.startswith("Stopped: game display or window geometry changed."):
        return "Focus Star Citizen and say calibrate starmap."
    if response.startswith(("Which destination did you mean:", "Did you mean ")):
        return "Destination ambiguous. Specify the full name and system."
    if (response.startswith("Destination \"") and response.endswith("is not in the navigation database.")
            or response.startswith("I couldn't find \"")
            or "No route input was sent." in response and (
                "isn't in the game yet." in response or "by UEX." in response)):
        return "Destination unavailable. Specify a different name."
    if response == "Navigation is busy. Say 'cancel route' first." or response.startswith("Navigation is stopping."):
        return "Navigation busy. Check Wingman."
    match = re.fullmatch(r"Route request sent for (.+)\. The in-game route was not verified\.", response)
    if match:
        return ("Route request sent. Check the Starmap."
                if _same_name(destination, match.group(1)) else _MISMATCH)
    match = re.fullmatch(r"Route to (.+) verified\.", response)
    if match:
        return "Route verified." if _same_name(destination, match.group(1)) else _MISMATCH
    return _UNCONFIRMED


async def request_route(wingman, destination: str) -> tuple[str, str]:
    """Invoke once. An exception or unfamiliar reply leaves the result unconfirmed."""
    destination = _destination(destination)
    if destination is None:
        message = "Specify an explicit destination name."
        return message, message
    if not available(wingman):
        return _UNAVAILABLE, _UNAVAILABLE
    try:
        result = await wingman.tools.invoke(_TOOL, {"destination": destination})
        if getattr(result, "skill", None) != _OWNER:
            return _UNCONFIRMED, _UNCONFIRMED
        message = _receipt(getattr(result, "response", None), destination)
        # Wingman plays the supplier's instant_response before invoke returns.
        # Only add a warning when that response missed a destination mismatch.
        played = getattr(result, "instant_response", None)
        if type(played) is str and played.strip() and message != _MISMATCH:
            return message, ""
        return message, message
    except Exception:
        # The supplier may have sent input before failing. Never retry.
        return _UNCONFIRMED, _UNCONFIRMED


async def plot(wingman, destination: str) -> str:
    return (await request_route(wingman, destination))[0]
