"""Speak selected cockpit gauges from Wingman's native, permissioned snapshot."""

from dataclasses import dataclass

from .navigation import _duration, _number


POWER = {"powerplants": "Power plant", "engines": "Engines", "weapons": "Weapons",
         "shield_generators": "Shield generators"}
GEAR = {"deployed": "Gear deployed.", "retracted": "Gear retracted.",
        "deploying": "Gear deploying.", "retracting": "Gear retracting."}
QUANTUM = {
    "QUANTUM_TRAVEL_STATE_TRAVELING": "In quantum.",
    "QUANTUM_TRAVEL_STATE_ALIGNING": "Quantum alignment.",
    "QUANTUM_TRAVEL_STATE_IDLE": "Quantum drive idle.",
    "QUANTUM_TRAVEL_STATE_OFF": "Quantum drive off.",
    "QUANTUM_TRAVEL_STATE_COOLDOWN": "Quantum drive cooling down.",
}
FIXED = frozenset({"Landed.", "Quantum preparation.", *GEAR.values(), *QUANTUM.values(),
                   *(f"{label} {flag}." for label in POWER.values() for flag in ("on", "off"))})


@dataclass(frozen=True)
class Reading:
    text: str
    context: tuple


def _decimal(value):
    return f"{value:.1f}".removesuffix(".0")


def _meters(value):
    number = _decimal(value)
    return number + (" meter" if number == "1" else " meters")


def _landing(vehicle, derived):
    if derived.get("in_jump") is not False:
        return None
    gear = vehicle.get("gear")
    label = GEAR.get(gear) if isinstance(gear, str) else None
    if vehicle.get("landed") is True:
        return " ".join(filter(None, ("Landed.", label))), ("landed", label)
    gauges = vehicle.get("instruments")
    if (vehicle.get("landed") is not False or derived.get("radar_valid") is not True
            or not isinstance(gauges, dict) or gauges.get("radar_altitude_sent") is not True):
        return None
    height = _number(gauges.get("radar_altitude"), 0.05, 99999)
    altitude = _number(gauges.get("altitude"), -100000, 10000000)
    if height is None or altitude is None or height == altitude:
        return None
    parts = [label] if label else []
    parts.append(f"Radar height {_meters(height)}.")
    # Core supplies zero for an absent indicator. Silence is safer than claiming level flight.
    rate = _number(gauges.get("vertical_speed"), -99999, 99999)
    direction = None
    if rate is not None and abs(rate) >= 0.1:
        direction = "Descending" if rate < 0 else "Climbing"
        parts.append(f"{direction} at {_meters(abs(rate))} per second.")
    return " ".join(parts), ("airborne", label, direction)


def _quantum(vehicle, derived):
    travel = vehicle.get("quantum_travel")
    phase = travel.get("state") if isinstance(travel, dict) else None
    if not isinstance(phase, str) or phase not in QUANTUM:
        return None
    moving = phase == "QUANTUM_TRAVEL_STATE_TRAVELING"
    if derived.get("in_jump") is not moving:
        return None
    parts = [QUANTUM[phase]]
    if moving:
        eta = _number(travel.get("eta_seconds"), 0, 86400)
        if eta:
            parts.append(f"Estimated arrival in {_duration(eta)}.")
        distance = _number(travel.get("remaining_distance_m"), 1000, 9.9999e13)
        if distance:
            if distance >= 99_000_000:
                amount = _decimal(distance / 1e9) + " million kilometers"
            else:
                km = _decimal(distance / 1000)
                amount = km + (" kilometer" if km == "1" else " kilometers")
            parts.append(f"{amount} remaining.")
    elif phase in ("QUANTUM_TRAVEL_STATE_IDLE", "QUANTUM_TRAVEL_STATE_ALIGNING"):
        gauges = (("Spool", _number(travel.get("spool_ratio"), 0, 1)),
                  ("Calibration", _number(travel.get("calibration_ratio"), 0, 1)))
        # Recorded flights often stay IDLE all the way up to the jump.
        if phase == "QUANTUM_TRAVEL_STATE_IDLE":
            if not any(value is not None and value > 0.01 for _, value in gauges):
                return parts[0], (phase,)
            parts[0] = "Quantum preparation."
        for label, ratio in gauges:
            if ratio is not None:
                percent = 100 if ratio == 1 else min(99, round(100 * ratio))
                parts.append(f"{label} {percent} percent.")
    return " ".join(parts), (phase, parts[0])


def read(topic, state):
    """Return only fixed phrases and bounded numbers. Never quote a name or a destination."""
    if not isinstance(state, dict) or state.get("broken"):
        return None
    pilot, vehicle, derived = (state.get(k) for k in ("player", "vehicle", "derived"))
    if (not all(isinstance(x, dict) for x in (pilot, vehicle, derived))
            or pilot.get("locomotion") != "seated" or pilot.get("crew_role") != "pilot"
            or vehicle.get("type") != "spaceship" or derived.get("player_down") is not False):
        return None
    if topic == "landing":
        result = _landing(vehicle, derived)
    elif topic == "quantum":
        result = _quantum(vehicle, derived)
    elif topic == "power":
        flags = vehicle.get("power")
        if (vehicle.get("power_sent") is not True or not isinstance(flags, dict)
                or not all(type(flags.get(k)) is bool for k in POWER)):
            return None
        text = " ".join(f"{label} {'on' if flags[key] else 'off'}." for key, label in POWER.items())
        result = text, (text,)
    else:
        return None
    if result is None:
        return None
    text, mode = result
    return Reading(text, (topic, vehicle.get("instance_id"), vehicle.get("class_name"), *mode))
