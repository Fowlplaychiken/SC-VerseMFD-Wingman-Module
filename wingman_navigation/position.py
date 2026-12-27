"""Local GPS checks. Game events may invalidate a fix, never issue game input."""

import asyncio
import threading
import time

from . import navigation, transport
from .events import EventAdapter, LiveSource, telemetry_access
from .orders import normalize

_TRIGGERS = frozenset(("pilot_entered", "mission_complete", "quantum_arrived",
                       "jump_ended", "respawned"))
_RESET = frozenset(("jump_started", "session_start", "telemetry_lost"))
_DISCARD = frozenset(("pilot_left", "telemetry_unknown", "flight_ended"))
_MOVED = _RESET | {"jump_ended", "quantum_arrived", "respawned"}
_BREAK = _MOVED | _DISCARD | {"pilot_entered"}
_SEAT_BREAK = {"pilot_entered", "pilot_left", "session_start", "respawned",
               "telemetry_unknown", "telemetry_lost"}
_NEED = "For a new fix, enter slash showlocation in Star Citizen chat."
_KEY = "VerseGuide GPS"
_SEAT = "Auto GPS needs a live pilot seat. Check Wingman telemetry or Wingman Flight."
_STOPPED = "Auto GPS is off."
_RECEIVED = "VerseGuide received a new position fix."
_UNCONFIRMED = "No new position fix confirmed."
_LINES = {
    "recent": "Recent position fix.",
    "tracking": "Tracking an estimated position.",
    "needed": "Fix needed. Use /showlocation in game chat.",
    "offline": "Check the VerseGuide connection in VerseMFD.",
    "waiting": "Waiting for game telemetry.",
    "unavailable": "VerseGuide link unavailable.",
}


def _now_ms():
    return time.time_ns() // 1_000_000


def _has_position(wingman):
    try:
        return (wingman.skills.has("ScPosition") is True
                and wingman.tools.source("check_position") == "ScPosition")
    except Exception:
        return False


def is_position_shortcut(wingman, message, pilot):
    """Match a player-owned Position action without registering or invoking it."""
    if not _has_position(wingman):
        return False
    text = normalize(message, pilot=pilot)
    if not text:
        return False
    if text == "check my star citizen position":
        return True
    try:
        for command in wingman.commands.all():
            if len(command.actions or ()) != 1:
                continue
            action = getattr(command.actions[0], "skill_action", None)
            if (getattr(action, "skill_name", None) == "ScPosition"
                    and getattr(action, "function_name", None) == "read_position"
                    and any(normalize(phrase, pilot=pilot) == text
                            for phrase in command.instant_activation or ())):
                return True
    except Exception:
        pass
    return False


def fix_instructions(wingman):
    if _has_position(wingman):
        return ("Use slash showlocation in chat, or with the game focused, say "
                "check my Star Citizen position. I'll watch VerseGuide for 45 seconds.")
    return _NEED + " I'll watch VerseGuide for 45 seconds."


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

    def __init__(self, wingman, *, delay=.45, clock=time.monotonic, on_break=None, source=None, speak=None):
        self._wingman = wingman
        self._on_break = on_break
        self._speak = speak
        self._reminders = False
        self.source = source if source is not None else LiveSource()
        self._adapter = EventAdapter(self.notice, source=self.source, sample=self.sample)
        self._delay, self._clock = delay, clock
        self._lock = threading.RLock()
        self._enabled = False
        self._task = None
        self._token = 0
        self._since = 0
        self._last_check = self._last_hint = float("-inf")
        self._refused = False
        self._interval = 0
        self._seat_at = float("-inf")
        self._jump = False
        self._auto = self._offered = False
        self._state = None
        self._due = self._expires = self._after = 0

    def configure(self, enabled, *, reminders=True, interval=0):
        if not enabled:
            self.close()
            return
        with self._lock:
            if interval != self._interval:
                self.stop_auto()
                self._interval = interval if interval in (15, 30, 60) else 0
            elif not reminders and not self._auto:
                self.interrupt()
                self._after = 0
            self._enabled = True
            self._reminders = reminders
        self._adapter.start(self._wingman)

    def _seated(self):
        return self._enabled and 0 <= self._clock() - self._seat_at < 3

    def stop_auto(self):
        with self._lock:
            self._auto = self._offered = False
            self._state = None
            self._after = self._expires = 0
            self.interrupt()
        return _STOPPED

    def status(self):
        with self._lock:
            if not self._auto:
                return _STOPPED
            if not self._seated():
                return self.stop_auto()
            if self._jump:
                return "Auto GPS is on. Checks pause during the jump."
            line = _LINES.get(self._state, "Waiting for the next check.")
            return f"Auto GPS checks every {self._interval} seconds. {line}"

    def offer(self):
        with self._lock:
            if self._auto and self._seated():
                return False, self.status()
            if not self._interval:
                return False, "Choose an Auto GPS interval in Wingman Navigation settings first."
            if not self._seated() or self._jump:
                return False, _SEAT
            self._offered = True
            return True, (f"Check VerseGuide every {self._interval} seconds until you leave the seat? "
                          "New fixes still need a player command. Say confirm auto GPS.")

    async def confirm(self, current):
        with self._lock:
            if not self._offered or not self._seated() or self._jump:
                return "Start auto GPS again from the pilot seat."
            self._offered = False
            token = self._token
        data = self.current(await transport.request(wingman=self._wingman, source=self.source))
        if not current():
            return _STOPPED
        state = quality(data, _now_ms())
        with self._lock:
            if token != self._token or not self._seated() or self._jump:
                return _STOPPED
            if state in ("offline", "waiting"):
                return _STOPPED + " " + _LINES[state]
            self._auto, self._refused = True, False
            self._state, self._due = state, self._clock() + self._interval
            return f"Auto GPS on. Say stop auto GPS to end checks. {summary(data)}"

    def expect_fix(self, after_ms, baseline=None):
        """Watch for an independently requested fix. Never read the clipboard or issue input."""
        with self._lock:
            if (not self._seated() or self._jump or self._refused
                    or not (self._auto or self._reminders)):
                return False
            self.interrupt()
            # Reject a cached timestamp that looked like the future at the
            # start of this request, even if our clock catches up to it.
            if baseline:
                for key in ("spot.fix_time_ms", "route.fix.time_ms"):
                    stamp = baseline.get(key)
                    if _valid_stamp(stamp, 0, navigation._MAX_TIMESTAMP_MS):
                        after_ms = max(after_ms, stamp)
            self._after = after_ms
            self._expires = self._clock() + 45
            self._due = self._clock() + 2
            return True

    def sample(self, pilot, jumping):
        """Use the existing seat heartbeat. No timer survives a stopped source."""
        with self._lock:
            if not self._enabled:
                return
            now = self._clock()
            if pilot is not True or type(jumping) is not bool:
                self._seat_at = float("-inf")
                if self._auto or self._offered or self._after:
                    self.stop_auto()
                return
            if not self._seated() and (self._auto or self._offered or self._after):
                self.stop_auto()
            self._seat_at = now
            if self._jump != jumping:
                self._jump = jumping
                self._since = _now_ms()
                self._state = None
                self._after = self._due = 0
                self.interrupt()
            if jumping or self._refused:
                return
            if ((self._after and now >= self._expires)
                    or ((self._auto or self._after) and now >= self._due)):
                self._schedule()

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
            self._seat_at = float("-inf")
            self.stop_auto()
        self._adapter.stop()

    def notice(self, event):
        kind = event.kind
        if kind not in _TRIGGERS | _RESET | _DISCARD:
            return
        with self._lock:
            if not self._enabled:
                return
            if kind in _MOVED or kind == "pilot_left":
                self._since = _now_ms()
            if kind in _SEAT_BREAK:
                self._seat_at = float("-inf")
                self.stop_auto()
            elif kind in _BREAK:
                self.interrupt()
            if kind in _MOVED:
                self._state = None
                self._after = 0
                self._jump = kind == "jump_started"
        # Notifications may arrive on the flight link thread. Never acquire
        # the skill's lifecycle lock while holding the position lock.
        if kind in _BREAK and self._on_break:
            self._on_break()
        with self._lock:
            if (not self._enabled or not (self._reminders or self._auto) or self._refused
                    or self._jump
                    or kind not in _TRIGGERS):
                return
            if kind not in _BREAK and self._clock() - self._last_check < 4:
                return
            self._schedule()

    def _schedule(self):
        if self._task is not None and not self._task.done():
            return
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
                self._due = self._last_check + (3 if self._after else self._interval)
                expired = self._after and self._last_check >= self._expires
            data = {}
            state = None
            if not expired:
                try:
                    data = self.current(await transport.request(
                        wingman=self._wingman, background=True, source=self.source))
                    state = quality(data, _now_ms())
                except transport.Declined:
                    raise
                except transport.NotReady:
                    state = "unavailable"
            if not telemetry_access(self._wingman, source=self.source).allowed:
                return
            with self._lock:
                if token != self._token or not self._enabled or self._jump:
                    return
                if (self._auto or self._after) and not self._seated():
                    self.stop_auto()
                    return
                previous = self._state
                if state:
                    self._state = state
                spoken = ""
                stamp = data.get("spot.fix_time_ms" if data.get("spot.active") is True
                                 else "route.fix.time_ms")
                if self._after:
                    if self._clock() >= self._expires:
                        text = spoken = _UNCONFIRMED
                    elif state in ("recent", "tracking") and stamp > self._after:
                        text = spoken = _RECEIVED
                    else:
                        return
                    self._after = 0
                    self._due = self._clock() + self._interval
                elif state == "needed":
                    if ((not self._auto and data.get("route.active") is not True)
                            or self._clock() - self._last_hint < 90):
                        return
                    self._last_hint = self._clock()
                    text = _LINES[state]
                    if self._auto and state != previous:
                        spoken = "GPS needs a fresh fix."
                elif self._auto and state and state != previous:
                    text = _LINES[state]
                    if state in ("recent", "tracking") and previous in ("needed", "waiting", "offline"):
                        spoken = "VerseGuide tracking restored."
                else:
                    return
            hud = getattr(self._wingman, "hud", None)
            if hud and hud.info_enabled is True:
                if await hud.add_info(_KEY, text, duration=8):
                    return
            if spoken and self._speak:
                def current():
                    with self._lock:
                        return (token == self._token and self._seated() and not self._jump
                                and telemetry_access(self._wingman, source=self.source, hot=True).allowed)
                await self._speak(spoken, current)
        except transport.Declined:
            with self._lock:
                if token == self._token:
                    self._refused = True
                    self.stop_auto()
        except Exception:
            # Optional displays can close during a read. No retries or voice interruptions.
            return
