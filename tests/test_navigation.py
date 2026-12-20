# SPDX-License-Identifier: GPL-3.0-only
import math

import pytest

from wingman_navigation.navigation import report

NOW = 1_797_800_000_000
LIVE = {
    "link.connected": True,
    "telemetry.live": True,
    "route.active": True,
    "route.stale": False,
    "route.fix.time_ms": NOW - 90_000,
    "route.fix.uncertainty_m": 30,
    "route.heading_deg": 225,
    "route.heading_kind": "initial",
    "route.distance_m": 3500,
    "guide.state": "steer",
    "guide.warning": "none",
    "guide.estimated": False,
    "guide.drift_m": 30,
    "guide.heading_deg": 138,
    "guide.bearing_deg": 123,
    "guide.turn_deg": -15,
    "guide.on_course": False,
    "guide.distance_m": 1200,
    "guide.arrived": False,
    "guide.below_m": 80,
    "guide.eta_s": 90,
    "spot.active": True,
    "spot.stale": False,
    "spot.track_lost": False,
    "spot.source": "fix",
    "spot.fix_time_ms": NOW - 90_000,
    "sun.known": True,
    "sun.is_day": True,
    "sun.rise_in_s": 360,
    "sun.set_in_s": 120,
}


def say(topic, **changes):
    return report(topic, {**LIVE, **changes}, now_ms=NOW)


def test_current_course_and_heading_are_distinct_from_route_numbers():
    assert say("course") == "Left 15 degrees.\nHeading 123 degrees.\n1.2 kilometers."
    assert say("heading") == "Ship heading 138 degrees.\nDestination bearing 123 degrees."
    assert say("distance") == "1.2 kilometers."
    assert say("eta") == "Estimated arrival in 1 minute 30 seconds."
    assert say("status") == "Heading guide available."
    assert say("terrain") == "No active VerseGuide terrain warning."


@pytest.mark.parametrize(
    ("ship", "target", "turn", "on_course", "speech"),
    [
        (350, 12, 22, False, "Right 22 degrees."),
        (359, 2, 3, True, "On course."),
        (2, 359, -3, False, "Left 3 degrees."),
        (360, 0, 0, True, "On course."),
        (12.2, 359.9, -12.4, False, "Left 12 degrees."),
    ],
)
def test_wraparound_signed_turns_and_rounded_on_course_boundary(ship, target, turn, on_course, speech):
    assert say("course", **{
        "guide.heading_deg": ship,
        "guide.bearing_deg": target,
        "guide.turn_deg": turn,
        "guide.on_course": on_course,
    }).splitlines()[0] == speech


@pytest.mark.parametrize(
    "changes",
    [
        {"telemetry.live": False},
        {"telemetry.live": 1},
        {"route.stale": True},
        {"route.stale": None},
        {"route.active": False},
        {"route.fix.time_ms": None},
        {"route.fix.time_ms": NOW + 1},
        {"route.fix.time_ms": NOW / 1000},
        {"route.fix.time_ms": NOW - 0.5},
        {"spot.fix_time_ms": NOW - 91_000},
        {"route.fix.time_ms": NOW - 120_001},
        {"guide.state": "note"},
        {"guide.estimated": None},
        {"guide.warning": "UNTRUSTED TEXT"},
        {"guide.warning": ["none"]},
        {"guide.turn_deg": math.nan},
        {"guide.bearing_deg": True},
        {"guide.heading_deg": 10**1000},
        {"guide.bearing_deg": 361},
        {"guide.turn_deg": 15},
        {"guide.on_course": True},
    ],
)
def test_invalid_or_inconsistent_guide_withholds_steering(changes):
    assert say("course", **changes) == "Course unavailable."


def test_disconnected_and_invalid_clock_withhold_every_topic():
    assert say("daylight", **{"link.connected": 1}) == "VerseGuide link unavailable."
    assert report("course", LIVE, now_ms=True) == "Course unavailable."
    assert report("course", LIVE, now_ms=-1) == "Course unavailable."
    assert report("course", LIVE, now_ms=10**1000) == "Course unavailable."


def test_only_current_warning_takes_precedence_over_other_reports():
    change = {"guide.warning": "pull_up", "guide.turn_deg": math.nan}
    for topic in ("course", "heading", "arrival", "daylight", "terrain", "status", "fix", "distance", "eta"):
        assert say(topic, **change) == "Terrain warning. Pull-up alert."
    assert say("course", **change, **{"telemetry.live": False}) == "Course unavailable."
    assert say("terrain", **{"guide.warning": "sink_rate"}) == "Terrain warning. High sink rate."
    assert say("terrain", **{"guide.warning": "too_low"}) == "Terrain warning. Too low."


def test_estimated_ground_track_has_a_bounded_window_and_limited_uncertainty():
    estimate = {
        "guide.estimated": True,
        "guide.drift_m": 500,
        "route.fix.time_ms": NOW - 600_000,
        "spot.fix_time_ms": NOW - 600_000,
    }
    assert say("course", **estimate) == (
        "Estimated position. Uncertainty 500 meters.\nLeft 15 degrees.\nHeading 123 degrees."
    )
    for changes in (
        {"guide.drift_m": 501},
        {"guide.drift_m": None},
        {"guide.drift_m": 20},
        {"route.fix.time_ms": NOW - 600_001, "spot.fix_time_ms": NOW - 600_001},
        {"spot.track_lost": True},
        {"spot.stale": True},
    ):
        assert say("course", **(estimate | changes)) == "Course unavailable."


def test_explicit_terrain_alert_survives_unreliable_horizontal_estimate():
    warning = {"guide.warning": "pull_up", "guide.estimated": True, "guide.drift_m": 501}
    for topic in ("terrain", "course", "daylight", "fix"):
        assert say(topic, **warning) == "Terrain warning. Pull-up alert."
        for failed in ({"route.stale": True}, {"telemetry.live": False},
                       {"spot.fix_time_ms": NOW - 1}, {"guide.state": "off"}):
            assert "alert" not in say(topic, **(warning | failed))


def test_uncertainty_withholds_bearing_and_turn_and_disables_optimistic_status():
    for estimate in (False, True):
        for distance in (0, 100, 500):
            for topic in ("heading", "course", "status"):
                text = say(topic, **{"guide.estimated": estimate, "guide.drift_m": 500,
                                    "guide.arrived": True, "guide.distance_m": distance})
                assert text == "Position uncertain. Get a fresh fix."
    assert say("status", **{"guide.turn_deg": None}) == "Heading guide unavailable."
    assert say("course", **{"guide.arrived": True}) == "Course unavailable."
    assert say("heading", **{"guide.state": "off", "route.distance_m": 20}) == "Heading unavailable."


def test_rounded_sun_event():
    assert say("daylight", **{"sun.set_in_s": 0}).endswith("Sunset imminent.")
    assert say("daylight", **{"sun.is_day": False, "sun.rise_in_s": 0}).endswith("Sunrise imminent.")


def test_planned_route_reports_never_become_current_steering():
    no_guide = {"guide.state": "off", "telemetry.live": False}
    assert say("heading", **no_guide) == "Route from last fix.\nInitial heading 225 degrees."
    assert say("distance", **no_guide) == "Route from last fix.\n3.5 kilometers."
    assert say("course", **no_guide) == "Course unavailable."
    assert say("heading", **no_guide, **{"route.heading_kind": "untrusted route name"}) == (
        "Heading unavailable."
    )
    assert say("distance", **no_guide, **{"route.stale": True}) == "Distance unavailable."


def test_arrival_uses_horizontal_distance_and_reports_signed_height_as_observation():
    assert say("arrival") == "1.2 kilometers remaining.\nDestination 80 meters below."
    near = {"guide.arrived": True, "guide.distance_m": 480, "guide.below_m": -120}
    assert say("arrival", **near, **{"route.arrived": False}) == (
        "Near the destination.\nDestination 120 meters above."
    )
    assert say("eta", **near) == "Arrival estimate unavailable."
    assert say("arrival", **{"guide.arrived": True}) == "Arrival status unavailable."
    assert say("distance", **{"guide.arrived": True}) == "Distance unavailable."
    assert say("arrival", **{"guide.below_m": 0}) == (
        "1.2 kilometers remaining.\nDestination at your altitude."
    )
    assert say("arrival", **{"guide.below_m": math.inf}) == "1.2 kilometers remaining."


def test_current_daylight_is_scoped_to_its_own_fix_or_estimate():
    assert say("daylight") == "Daylight at last fix.\nSunset in about 2 minutes."
    assert say("daylight", **{"sun.is_day": False, "sun.rise_in_s": 43}) == (
        "Night at last fix.\nSunrise in about 43 seconds."
    )
    assert say("daylight", **{"spot.source": "estimate"}) == (
        "Daylight at estimated position.\nSunset in about 2 minutes."
    )
    assert say("daylight", **{"sun.rise_in_s": None, "sun.set_in_s": None}) == "Daylight at last fix."
    for changes in (
        {"spot.fix_time_ms": NOW - 120_001},
        {"spot.stale": True},
        {"spot.track_lost": True},
        {"spot.source": "estimate", "telemetry.live": False},
        {"sun.is_day": False},
        {"sun.set_in_s": -3},
        {"sun.known": False},
    ):
        assert say("daylight", **changes) == "Daylight information unavailable."


def test_fix_age_and_unknown_inputs_do_not_leak_coordinates_or_names():
    assert say("fix", **{"route.to.name": "SECRET", "spot.lat_deg": 34}) == (
        "Last location fix 1 minute 30 seconds ago."
    )
    assert say("fix", **{"spot.fix_time_ms": NOW - 123_000}) == "Location fix is old."
    assert say("fix", **{"spot.fix_time_ms": NOW - 500}) == "Location fix just received."
    assert say("fix", **{"spot.fix_time_ms": 0}) == "Location fix unavailable."
    assert say("fix", **{"spot.stale": True}) == "Location fix unavailable."
