"""Exercise the facade contract with synthetic responses only."""

import asyncio
from types import SimpleNamespace

import pytest

from wingman_navigation.starmap import available, plot


class Tools:
    def __init__(self):
        self.owner = "SetRouteAI"
        self.result_owner = "SetRouteAI"
        self.response = ""
        self.calls = []

    def source(self, name):
        return self.owner if name == "plot_route" else None

    async def invoke(self, name, args):
        self.calls.append((name, args))
        if isinstance(self.response, Exception):
            raise self.response
        return SimpleNamespace(skill=self.result_owner, response=self.response)


@pytest.fixture
def host():
    return SimpleNamespace(tools=Tools(), skills=SimpleNamespace(has=lambda name: name == "SetRouteAI"))


def run(host, destination):
    return asyncio.run(plot(host, destination))


@pytest.mark.parametrize("destination", [
    "", " x", "x", "my mission", "mission", "take me to Daymar", "https://private",
    "New Babbage\n", "Daymar; cancel", "A" * 65, None, 12, ["Daymar"], "Daymar  Station",
])
def test_invalid_destination_never_invokes(host, destination):
    assert run(host, destination) == "Specify an explicit destination name."
    assert host.tools.calls == []


def test_disabled_and_wrong_owner_fail_closed(host):
    host.skills.has = lambda _: False
    assert not available(host)
    assert run(host, "Daymar") == "SetRouteAI is unavailable."
    host.skills.has = lambda _: True
    host.tools.owner = "OtherSkill"
    assert not available(host)
    assert run(host, "Daymar") == "SetRouteAI is unavailable."
    assert host.tools.calls == []


@pytest.mark.parametrize("destination,response,expected", [
    ("new babbage", "Route request sent for New Babbage. The in-game route was not verified.",
     "Route request sent. Check the Starmap."),
    ("cru l1", "Route request sent for CRU-L1 Ambitious Dream Station. The in-game route was not verified.",
     "Route request sent. Check the Starmap."),
    ("Daymar", "Route to Daymar verified.", "Route verified."),
    ("Daymar", "Route to Lorville verified.", "Route may differ. Check the Starmap."),
    ("Daymar", "Route request sent for Lorville. The in-game route was not verified.",
     "Route may differ. Check the Starmap."),
    ("area 18", "Route request sent for Area18. The in-game route was not verified.",
     "Route request sent. Check the Starmap."),
    ("Daymar", "Calibration is required. Focus Star Citizen and say 'calibrate starmap'.",
     "Focus Star Citizen and say calibrate starmap."),
    ("Daymar", "Calibration is unreadable; the original was preserved and backed up.",
     "Focus Star Citizen and say calibrate starmap."),
    ("Daymar", "Stopped: Star Citizen lost foreground focus. No further route input was sent.",
     "Focus Star Citizen and try again."),
    ("Daymar", "Stopped: game display or window geometry changed. Recalibrate before routing.",
     "Focus Star Citizen and say calibrate starmap."),
    ("Daymar", "Which destination did you mean: PRIVATE, or PRIVATE?",
     "Destination ambiguous. Specify the full name and system."),
    ("Daymar", "Did you mean PRIVATE?", "Destination ambiguous. Specify the full name and system."),
    ("Daymar", 'Destination "PRIVATE" is not in the navigation database.',
     "Destination unavailable. Specify a different name."),
    ("Daymar", "Navigation is busy. Say 'cancel route' first.", "Navigation busy. Check Wingman."),
    ("Daymar", "Route to PRIVATE not confirmed — check the Starmap.", "Route unconfirmed. Check the Starmap."),
    ("Daymar", "Route to Daymar verified. Some clipboard content couldn't be kept.",
     "Check clipboard and Starmap."),
    ("Daymar", "PRIVATE provider error", "Route unconfirmed. Check the Starmap."),
])
def test_native_response_forms_are_bounded_and_never_retried(host, destination, response, expected):
    host.tools.response = response
    assert run(host, destination) == expected
    assert host.tools.calls == [("plot_route", {"destination": destination})]


def test_failure_or_owner_change_is_uncertain_and_never_retried(host):
    host.tools.response = RuntimeError("PRIVATE")
    assert run(host, "Daymar") == "Route unconfirmed. Check the Starmap."
    assert len(host.tools.calls) == 1
    host.tools.response = "Route to Daymar verified."
    host.tools.result_owner = "OtherSkill"
    assert run(host, "Daymar") == "Route unconfirmed. Check the Starmap."
    assert len(host.tools.calls) == 2
