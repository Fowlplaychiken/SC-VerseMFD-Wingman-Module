"""Local GPS checks. Game events may invalidate a fix, never issue game input."""

import asyncio
import threading
import time

from . import navigation, transport
from .events import EventAdapter, LiveSource, telemetry_access

_TRIGGERS = frozenset(("pilot_entered", "mission_complete", "quantum_arrived",
                       "jump_ended", "respawned"))
_RESET = frozenset(("jump_started", "session_start", "telemetry_lost"))
_DISCARD = frozenset(("pilot_left", "telemetry_unknown", "flight_ended"))
_MOVED = _RESET | {"jump_ended", "quantum_arrived", "respawned"}
_BREAK = _MOVED | _DISCARD | {"pilot_entered"}
_NEED = "For a new fix, enter slash showlocation in Star Citizen chat."
_KEY = "VerseGuide GPS"


def _now_ms():
    return time.time_ns() // 1_000_000


def _valid_stamp(value, since, now):
    return (type(value) in (int, float) and 0 < value <= now
            and value == int(value) and value >= since)


def filter_fix(data, since):
    """Never guide from a pre-jump or prior-session fix during a delayed update."""
    if not since:
        return data
    values = dict(data)
    now = _now_ms()
    for group, key in (("spot", "spot.fix_time_ms"), ("route", "route.fix.time_ms")):
        if data.get(group + ".active") is True and not _valid_stamp(data.get(key), since, now):
            values[group + ".stale"] = True
    return values


def quality(data, now_ms):
    """Classify one local snapshot without recording coordinates or a destination."""
    if data.get("link.connected") is not True:
        return "offline"
    if data.get("telemetry.live") is not True:
        return "waiting"
    routed = data.get("route.active") is True
    spot = data.get("spot.active") is True
    if routed and data.get("route.stale") is not False:
        return "needed"
    if spot and (data.get("spot.stale") is not False or data.get("spot.track_lost") is not False):
        return "needed"
    stamp = data.get("spot.fix_time_ms") if spot else data.get("route.fix.time_ms")
    if not (routed or spot) or not _valid_stamp(stamp, 0, now_ms):
        return "needed"
    if routed:
        route_stamp = data.get("route.fix.time_ms")
        if not _valid_stamp(route_stamp, 0, now_ms) or route_stamp != stamp:
            return "needed"
        uncertainty = data.get("route.fix.uncertainty_m")
        if uncertainty is not None and navigation._number(
                uncertainty, 0, navigation._MAX_UNCERTAINTY_M) is None:
            return "needed"
    age = now_ms - stamp
    if data.get("guide.state") == "steer" and routed:
        estimate = navigation._guide_estimate(data, age, age if spot else None)
        if estimate is None:
            return "needed"
        return "tracking" if estimate else "recent"
    if spot and data.get("spot.source") != "fix":
        # Without the guide our link has no horizontal accuracy for an estimate.
        return "needed"
    return "recent" if age <= navigation._MAX_FIX_AGE_MS else "needed"


def summary(data):
    state = quality(data, _now_ms())
    if state == "offline":
        return "Check the VerseGuide connection in VerseMFD."
    if state == "waiting":
        return "Waiting for game telemetry."
    if state == "tracking":
        return "VerseGuide is tracking your estimated position."
    if state == "recent":
        return "VerseGuide has a recent fix."
    return _NEED


class PositionChecks:
    """Short, coalesced reads on the Core callback loop. No polling worker."""

    def __init__(self, wingman, *, delay=.45, clock=time.monotonic, on_break=None, source=None):
        self._wingman = wingman
        self._on_break = on_break
        self._reminders = False
        self.source = source if source is not None else LiveSource()
        self._adapter = EventAdapter(self.notice, source=self.source)
        self._delay, self._clock = delay, clock
        self._lock = threading.RLock()
        self._enabled = False
        self._task = None
        self._token = 0
        self._since = 0
        self._last_check = self._last_hint = float("-inf")
        self._refused = False

    def configure(self, enabled, *, reminders=True):
        if not enabled:
            self.close()
            return
        with self._lock:
            self._enabled = True
            self._reminders = reminders
            if not reminders:
                self.interrupt()
        self._adapter.start(self._wingman)

    def current(self, data):
        with self._lock:
            return filter_fix(data, self._since)

    def interrupt(self):
        """Give a pilot request priority over a background display read."""
        with self._lock:
            self._token += 1
            task, self._task = self._task, None
        if task and not task.done():
            try:
                task.get_loop().call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass  # The supplier loop has already closed.

    def close(self):
        with self._lock:
            self._enabled = False
        self._adapter.stop()
        self.interrupt()

    def notice(self, event):
        kind = event.kind
        if kind not in _TRIGGERS | _RESET | _DISCARD:
            return
        with self._lock:
            if not self._enabled:
                return
            if kind in _MOVED or kind == "pilot_left":
                self._since = _now_ms()
            if kind in _BREAK:
                self.interrupt()
        # Notifications may arrive on the flight link thread. Never acquire
        # the skill's lifecycle lock while holding the position lock.
        if kind in _BREAK and self._on_break:
            self._on_break()
        with self._lock:
            if (not self._enabled or not self._reminders or self._refused
                    or kind not in _TRIGGERS):
                return
            if self._task is not None and not self._task.done():
                return
            if kind not in _BREAK and self._clock() - self._last_check < 4:
                return
            # Run only on the loop delivering this event, without a polling job.
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return
            self._task = loop.create_task(self._check(self._token))

    async def _check(self, token):
        try:
            await asyncio.sleep(self._delay)
            with self._lock:
                if token != self._token or not self._enabled:
                    return
                self._last_check = self._clock()
            data = self.current(await transport.request(
                wingman=self._wingman, background=True, source=self.source))
            if not telemetry_access(self._wingman, source=self.source).allowed:
                return
            if data.get("route.active") is not True or quality(data, _now_ms()) != "needed":
                return
            hud = getattr(self._wingman, "hud", None)
            if not hud or hud.info_enabled is not True:
                return
            with self._lock:
                if (token != self._token or not self._enabled
                        or self._clock() - self._last_hint < 90):
                    return
                self._last_hint = self._clock()
            text = "Fix needed. Use /showlocation in game chat."
            await hud.add_info(_KEY, text, duration=8)
        except transport.Declined:
            self._refused = True
        except Exception:
            # Optional displays can close during a read. No retries or voice interruptions.
            return
