# SPDX-License-Identifier: GPL-3.0-only
"""Format requested VerseGuide reports from one validated-link state snapshot."""

_MAX_FIX_AGE_MS = 120_000
_MAX_ESTIMATED_FIX_AGE_MS = 600_000
# VerseGuide asks for a new fix at 500 m of total position uncertainty.
_MAX_UNCERTAINTY_M = 500
_MAX_DISTANCE_M = 50_000_000
_MAX_DURATION_S = 7 * 24 * 60 * 60
_MAX_TIMESTAMP_MS = 2**53 - 1
_REFRESH = "Position uncertain. Get a fresh fix."

_WARNING_TEXT = {
    "too_low": "Terrain warning. Too low.",
    "sink_rate": "Terrain warning. High sink rate.",
    "pull_up": "Terrain warning. Pull-up alert.",
}
_UNAVAILABLE = {
    "course": "Course unavailable.",
    "heading": "Heading unavailable.",
    "distance": "Distance unavailable.",
    "arrival": "Arrival status unavailable.",
    "daylight": "Daylight information unavailable.",
    "status": "Heading guide unavailable.",
    "terrain": "Terrain warning status unavailable.",
    "eta": "Arrival estimate unavailable.",
    "fix": "Location fix unavailable.",
}


def _number(value: object, low: int, high: int) -> int | float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
        return value
    return None


def _age(value: object, now_ms: int) -> int | None:
    timestamp = _number(value, 1, now_ms)
    if timestamp is None or int(timestamp) != timestamp:
        return None
    return now_ms - int(timestamp)


def _distance(meters: int | float) -> str:
    if meters >= 1000:
        kilometers = f"{meters / 1000:.1f}".removesuffix(".0")
        unit = "kilometer" if kilometers == "1" else "kilometers"
        return f"{kilometers} {unit}"
    count = round(meters)
    unit = "meter" if count == 1 else "meters"
    return f"{count} {unit}"


def _duration(seconds: int | float) -> str:
    minutes, seconds_left = divmod(round(seconds), 60)
    hours, minutes_left = divmod(minutes, 60)
    units = ((hours, "hour"), (minutes_left, "minute")) if hours else (
        (minutes_left, "minute"), (seconds_left, "second")
    )
    parts = [f"{count} {unit if count == 1 else unit + 's'}" for count, unit in units if count]
    return " ".join(parts) or "less than 1 second"


def _heading(value: int | float) -> int:
    # VerseGuide rounds before publishing and can emit 360.0.
    return round(value) % 360


def _steering(values: dict[str, object]) -> tuple[int, int, str] | None:
    ship = _number(values.get("guide.heading_deg"), 0, 360)
    target = _number(values.get("guide.bearing_deg"), 0, 360)
    turn = _number(values.get("guide.turn_deg"), -180, 180)
    on_course = values.get("guide.on_course")
    if ship is None or target is None or turn is None or type(on_course) is not bool:
        return None
    # Heading, bearing and turn are each rounded to a tenth by the producer.
    if abs((target - ship - turn + 180) % 360 - 180) > 0.16:
        return None
    # The flag uses the unrounded turn, so either flag fits a published 3.0°.
    if abs(turn) != 3 and on_course != (abs(turn) < 3):
        return None
    direction = "Left" if turn < 0 else "Right"
    instruction = "On course." if on_course else f"{direction} {round(abs(turn))} degrees."
    return _heading(ship), _heading(target), instruction


def _live_guide(values, age, spot_age) -> bool:
    """Keep live terrain alerts independent of the horizontal position estimate."""
    return (
        age is not None
        and values.get("telemetry.live") is True
        and values.get("guide.state") == "steer"
        and values.get("spot.stale") is not True
        and (spot_age is None or spot_age == age)
    )


def _guide_estimate(
    values: dict[str, object], age: int | None, spot_age: int | None
) -> str | None:
    """Return the voice qualifier, or None when guide freshness is unproven."""
    estimated = values.get("guide.estimated")
    if not _live_guide(values, age, spot_age) or type(estimated) is not bool:
        return None

    for key in ("route.fix.uncertainty_m", "guide.drift_m"):
        uncertainty = values.get(key)
        if uncertainty is not None and _number(uncertainty, 0, _MAX_UNCERTAINTY_M) is None:
            return None
    if not estimated:
        return "" if age <= _MAX_FIX_AGE_MS else None

    drift = _number(values.get("guide.drift_m"), 0, _MAX_UNCERTAINTY_M)
    fix_uncertainty = _number(values.get("route.fix.uncertainty_m"), 0, _MAX_UNCERTAINTY_M)
    if (
        drift is None
        or age > _MAX_ESTIMATED_FIX_AGE_MS
        or values.get("spot.track_lost") is True
        or (fix_uncertainty is not None and drift < fix_uncertainty)
    ):
        return None
    return f"Estimated position. Uncertainty {_distance(drift)}."


def _guide_report(
    topic: str, values: dict[str, object], estimate: str
) -> tuple[str, ...]:
    distance = _number(values.get("guide.distance_m"), 0, _MAX_DISTANCE_M)
    arrived = values.get("guide.arrived")
    # Distance is rounded to meters, so either flag fits a published 500 m.
    if distance is not None and type(arrived) is bool and distance != 500 and arrived != (distance < 500):
        distance = None
    distance_text = f"{_distance(distance)}." if distance is not None else ""
    if topic in ("course", "heading", "status"):
        steering = _steering(values)
        if steering is None or distance is None:
            return ()
        if distance <= max(values.get("guide.drift_m") or 0,
                           values.get("route.fix.uncertainty_m") or 0):
            # At least one plausible position places the target behind us.
            return (_REFRESH,)
        if topic == "status":
            return ("Heading guide available.",)
        ship, target, instruction = steering
        if topic == "heading":
            return f"Ship heading {ship} degrees.", f"Destination bearing {target} degrees."
        return instruction, f"Heading {target} degrees.", "" if estimate else distance_text

    if topic == "distance":
        return (distance_text,)
    if topic == "terrain":
        return ("No active VerseGuide terrain warning.",)

    if distance is None or type(arrived) is not bool:
        return ()
    if topic == "eta":
        eta = _number(values.get("guide.eta_s"), 0, _MAX_DURATION_S)
        return () if arrived or eta is None else (f"Estimated arrival in {_duration(eta)}.",)

    below = _number(values.get("guide.below_m"), -_MAX_DISTANCE_M, _MAX_DISTANCE_M)
    approach = "Near the destination." if arrived else f"{_distance(distance)} remaining."
    if below is None:
        return (approach,)
    if round(below) == 0:
        return approach, "Destination at your altitude."
    vertical = "below" if below > 0 else "above"
    return approach, f"Destination {_distance(abs(below))} {vertical}."


def _daylight(values: dict[str, object], spot_age: int | None) -> str:
    source = values.get("spot.source")
    day = values.get("sun.is_day")
    if (
        spot_age is None
        or spot_age > _MAX_FIX_AGE_MS
        or values.get("spot.track_lost") is not False
        or values.get("sun.known") is not True
        or type(day) is not bool
        or source not in ("fix", "estimate")
        or (source == "estimate" and values.get("telemetry.live") is not True)
    ):
        return _UNAVAILABLE["daylight"]

    rise_raw = values.get("sun.rise_in_s")
    set_raw = values.get("sun.set_in_s")
    rise = _number(rise_raw, 0, _MAX_DURATION_S)
    sunset = _number(set_raw, 0, _MAX_DURATION_S)
    if (rise_raw is not None and rise is None) or (set_raw is not None and sunset is None):
        return _UNAVAILABLE["daylight"]
    if rise is not None and sunset is not None and rise != sunset and day != (sunset < rise):
        return _UNAVAILABLE["daylight"]

    state = "Daylight" if day else "Night"
    location = "last fix" if source == "fix" else "estimated position"
    event, seconds = ("Sunset", sunset) if day else ("Sunrise", rise)
    if seconds is None:
        return f"{state} at {location}."
    if round(seconds) == 0:
        return f"{state} at {location}.\n{event} imminent."
    return f"{state} at {location}.\n{event} in about {_duration(seconds)}."


def report(topic: str, values: dict[str, object], *, now_ms: int) -> str:
    """Use Unix milliseconds for fix age, after the caller checks receipt freshness."""
    if not isinstance(topic, str) or topic not in _UNAVAILABLE:
        return "Navigation reading unavailable."
    if not isinstance(values, dict) or type(now_ms) is not int or not 1 <= now_ms <= _MAX_TIMESTAMP_MS:
        return _UNAVAILABLE[topic]
    if values.get("link.connected") is not True:
        return "VerseGuide link unavailable."

    route_active = values.get("route.active")
    route_stale = values.get("route.stale")
    route_age = None
    if route_active is True and route_stale is False and values.get("spot.stale") is not True:
        route_age = _age(values.get("route.fix.time_ms"), now_ms)
    spot_active = values.get("spot.active")
    spot_age = None
    if spot_active is True and values.get("spot.stale") is False:
        spot_age = _age(values.get("spot.fix_time_ms"), now_ms)
    estimate = _guide_estimate(values, route_age, spot_age)
    warning = values.get("guide.warning")
    if (type(warning) is str and warning in _WARNING_TEXT
            and (estimate is not None or (
                _live_guide(values, route_age, spot_age) and route_age <= _MAX_FIX_AGE_MS
            ))):
        return _WARNING_TEXT[warning]

    if topic in ("daylight", "fix"):
        if topic == "daylight":
            return _daylight(values, spot_age)
        age = route_age if spot_active is False or spot_active is None else spot_age
        if age is None:
            return _UNAVAILABLE[topic]
        if age > _MAX_FIX_AGE_MS:
            return "Location fix is old."
        if age < 1000:
            return "Location fix just received."
        return f"Last location fix {_duration(age // 1000)} ago."

    if estimate is not None and warning == "none":
        lines = _guide_report(topic, values, estimate)
        if lines == (_REFRESH,):
            return _REFRESH
        if any(lines):
            return "\n".join(line for line in (estimate, *lines) if line)
    if route_age is not None and route_age <= _MAX_FIX_AGE_MS and values.get("guide.state") in ("off", "note"):
        if topic == "heading":
            heading = _number(values.get("route.heading_deg"), 0, 360)
            kind = values.get("route.heading_kind")
            distance = _number(values.get("route.distance_m"), 0, _MAX_DISTANCE_M)
            radius = _number(values.get("route.fix.uncertainty_m", 0), 0, _MAX_UNCERTAINTY_M)
            if (heading is not None and kind in ("constant", "initial")
                    and distance is not None and radius is not None and distance > radius):
                return f"Route from last fix.\n{kind.capitalize()} heading {_heading(heading)} degrees."
        if topic == "distance":
            distance = _number(values.get("route.distance_m"), 0, _MAX_DISTANCE_M)
            if distance is not None:
                return f"Route from last fix.\n{_distance(distance)}."
    if topic == "status":
        if route_active is False:
            return "No active route."
        if route_stale is True:
            return "Route fix is stale."
        if values.get("telemetry.live") is False:
            return "Live telemetry unavailable."
    return _UNAVAILABLE[topic]
