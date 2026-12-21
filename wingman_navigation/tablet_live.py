"""Read-only status for a single local companion, shared by all paired screens."""

from __future__ import annotations

import asyncio
import json
import time

from . import tablet_actions as actions

try:
    import sc_panel_link_v1 as panel_link
except ModuleNotFoundError:
    from . import sc_panel_link_v1 as panel_link

# A tool must be present under its real skill name at handshake AND on each read.
# No timer labels, game text, voice response or file names cross the link.
SOURCES = {"radio": "status", "wilma": "wilma_status", "timers": "timers_status"}
_WARNING_KEYS = frozenset((
    "shields", "fuel", "quantum_fuel", "hull", "armor", "oxygen", "suit_oxygen",
    "power", "heat", "fire", "emp", "hydration", "nutrition", "health", "blood_loss",
    "incapacitation", "collision", "impact", "life_support", "torque", "vehicle_health", "boost",
    "blood_oxygen", "smoke", "pressure", "life_support_demand", "radar", "engines", "flight",
    "missile", "decoy", "noise", "stick_shaker", "thrusters", "overdose", "air",
    "hot", "cold", "core_low", "core_high", "component", "weapons", "quantum_drive",
    "radiation", "atmosphere",
))
_HEARTBEAT = 3.0


def family(action):
    for name in ("wilma", "chatter", "timer"):
        if action.startswith(name):
            return "timers" if name == "timer" else name
    return "radio"


def _packet(value):
    packet = json.loads(value)
    if type(packet) is not dict or type(packet.get("v")) is not int or packet["v"] != 1:
        raise ValueError("Unsupported status")
    return packet


def _radio(text, *, console=False):
    data = _packet(text)
    state = data.get("state")
    if state not in ("idle", "playing", "paused", "unknown"):
        return None
    volume, muted = data.get("volume"), data.get("muted")
    active = state in ("playing", "paused")
    # Older Controls require exactly four fields, even on a new SC Radio.
    song = actions.panel_label(data.get("song"), 96) if console and active else None
    return {
        **({"song": song} if song else {}),
        "state": state,
        "volume": volume if type(volume) is int and 0 <= volume <= 100 else None,
        "muted": muted if type(muted) is bool else None,
        "station": actions._station_label(data.get("station"), native=console) if active else None,
    }


def _wilma(text):
    data = _packet(text)
    state, muted = data.get("state"), data.get("muted")
    if state not in ("watching", "starting", "standby", "stopped", "unavailable") or type(muted) is not bool:
        return None
    warning = data.get("warning")
    cue = None
    if (type(warning) is dict and state == "watching"
            and type(warning.get("key")) is str and warning["key"] in _WARNING_KEYS
            and type(warning.get("rank")) is int and 1 <= warning["rank"] <= 3
            and type(warning.get("ttl_ms")) is int and 0 < warning["ttl_ms"] <= 2000):
        cue = {key: warning[key] for key in ("key", "rank", "ttl_ms")}
    return {"state": state, "muted": muted, "warning": cue}


async def read(wingman, source, *, console=False):
    """Read a provider's typed snapshot, never a model tool or a chat message."""
    owner, name = actions._TOOLS[SOURCES[source]]
    if not actions._owned(wingman, owner, name):
        return None
    text = await panel_link.sample(wingman, source)
    if text is None or not actions._owned(wingman, owner, name):
        return None
    if source == "radio":
        return _radio(text, console=console)
    if source == "wilma":
        return _wilma(text)
    data = _packet(text)
    count, remaining = data.get("count"), data.get("remaining_s")
    if type(count) is not int or not 0 <= count <= 9999:
        return None
    message = f"Timers: {count}"
    if count and type(remaining) is int and 0 <= remaining < 86400:
        minutes, seconds = divmod(remaining, 60)
        message += f"  Next {minutes // 60:02d}:{minutes % 60:02d}:{seconds:02d}"
    elif count and type(remaining) is int and 86400 <= remaining < 86400 * 100000:
        days, rest = divmod(remaining, 86400)
        message += f"  Next {days}d {rest // 3600:02d}h"
    return message


async def status_reply(wingman, action):
    """Use the same private projection for a tap as for an automatic refresh."""
    source = family(action)
    if SOURCES.get(source) != action:
        return None
    value = await read(wingman, source)
    if value is None:
        return None  # Older versions only provide the public status tool.
    if source == "timers":
        return value
    if source == "radio":
        if value["state"] == "unknown":
            return "Radio: status unavailable"
        return "Radio: " + value["state"]
    return "Wilma: " + value["state"]


async def watch(ws, wingman, session, source, changed, clock=time.time, *, console=False):
    """One reader per source, never one per tablet. A slow source cannot stall another."""
    previous = object()
    sent = 0.0
    sequence = 0
    while True:
        changed.clear()
        started = time.monotonic()
        stamp = int(clock() * 1000)
        try:
            async with asyncio.timeout(0.9):
                value = await read(wingman, source, console=console)
        except Exception:
            value = None
        # An intervening command supersedes this sample. Read again after the tap.
        if changed.is_set():
            continue
        warning = source == "wilma" and value and value["warning"]
        if warning and time.monotonic() - started >= warning["ttl_ms"] / 1000:
            value["warning"] = warning = None
        if value != previous or warning or started - sent >= _HEARTBEAT:
            sequence += 1
            await ws.send(json.dumps({
                "t": "controls.live", "v": 1, "session": session, "source": source,
                "seq": sequence, "at": stamp, "value": value,
            }, allow_nan=False))
            previous = value
            sent = started
        # Each add-on's clock runs locally. Only confirmed cues and changed values
        # need to cross the link between heartbeats. No AI or player invocation.
        interval = 1.5
        if source == "wilma" and value:
            interval = 0.25 if warning or value["state"] == "watching" else 0.75
        elif source == "radio" and value and value["state"] in ("playing", "paused"):
            interval = 0.75
        try:
            await asyncio.wait_for(changed.wait(), timeout=max(0.05, interval - (time.monotonic() - started)))
        except TimeoutError:
            pass
