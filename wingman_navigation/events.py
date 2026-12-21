"""Read-only notices from Wingman v3's existing event subscriptions.

Start and stop on the Wingman lifecycle loop. The callback runs on Core's
event loop and must only enqueue a notice for the owner's decision loop.
No log text, location, identifiers, or telemetry is forwarded.
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
import threading
import time


@dataclass(frozen=True)
class Notice:
    kind: str
    source: str


@dataclass(frozen=True)
class TelemetryAccess:
    """Only an explicitly unreleased native reader permits the legacy feed."""

    native: object | None = None
    legacy: bool = False

    @property
    def allowed(self):
        return self.legacy or self.native is not None


def telemetry_access(wingman):
    try:
        reader = wingman.sc_telemetry
        released = reader.released
        if released is False:
            return TelemetryAccess(legacy=True)
        if released is True and reader.available is True:
            return TelemetryAccess(native=reader)
    except Exception:
        pass
    return TelemetryAccess()


_LOG = {
    "mission_complete": "mission_complete",
    "qt_arrived": "quantum_arrived",
    "session_start": "session_start",
}
_TELEMETRY = {
    "jump_started": "jump_started",
    "jump_finished": "jump_ended",
    "respawned": "respawned",
}
_MAX_AGE = 15.0


class EventAdapter:
    """Subscribe only to enabled public facades and forward bounded notices."""

    def __init__(self, callback, *, clock=time.time):
        self._callback = callback
        self._clock = clock
        self._lock = threading.RLock()
        self._generation = 0
        self._subscriptions = []
        self._running = False
        self._log = self._telemetry = None
        self._seen = deque(maxlen=128)
        self._pilot = None
        self._airborne = False
        self._last_nonpilot = None
        self._last_arrival = None
        self._state_live = False

    def start(self, wingman) -> bool:
        """Attach once. False means no available source or registration failed."""
        if self._running:
            return True
        if self._subscriptions and not self.stop():
            return False
        self._generation += 1
        generation = self._generation
        self._seen.clear()
        self._pilot = None
        self._airborne = False
        self._last_nonpilot = None
        self._last_arrival = None
        self._state_live = False
        try:
            log = getattr(wingman, "sc_gamelog", None)
            self._log = log if log is not None and log.available is True else None
            self._telemetry = telemetry_access(wingman).native
            if self._log is not None:
                for name in _LOG:
                    self._subscriptions.append(self._log.on(
                        name, lambda event, g=generation: self._on_log(g, event)))
            if self._telemetry is not None:
                for name in _TELEMETRY:
                    self._subscriptions.append(self._telemetry.on(
                        name, lambda event, g=generation: self._on_telemetry(g, event)))
                self._subscriptions.append(self._telemetry.on_state(
                    lambda state, g=generation: self._on_state(g, state), interval=1.0))
            self._running = bool(self._subscriptions)
            return self._running
        except Exception:
            self.stop()
            return False

    def stop(self) -> bool:
        """Detach owned subscriptions. Stale callbacks are ignored even on failure."""
        with self._lock:
            self._running = False
            self._generation += 1
            subscriptions, self._subscriptions = self._subscriptions, []
            self._log = self._telemetry = None
            self._pilot = None
            self._last_nonpilot = self._last_arrival = None
            self._state_live = False
            self._seen.clear()
        failed = []
        for sub in subscriptions:
            try:
                sub.unsubscribe()
            except Exception:
                failed.append(sub)
        self._subscriptions.extend(failed)
        return not failed

    def _current(self, generation):
        return self._running and generation == self._generation

    def _fresh(self, stamp):
        try:
            if isinstance(stamp, datetime):
                if stamp.tzinfo is None or stamp.utcoffset() is None:
                    return False
                stamp = stamp.timestamp()
            if type(stamp) not in (int, float):
                return False
            return -2 <= self._clock() - stamp <= _MAX_AGE
        except (ValueError, OverflowError, OSError):
            return False

    def _notice(self, kind, source, key=None):
        # Called under the lock. Keep only event metadata for duplicate suppression.
        if key is not None:
            if key in self._seen:
                return False
            self._seen.append(key)
        if kind in ("quantum_arrived", "jump_ended"):
            now = self._clock()
            if self._last_arrival is not None and 0 <= now - self._last_arrival < 8:
                return False
            self._last_arrival = now
        self._callback(Notice(kind, source))
        return True

    def _on_log(self, generation, event):
        with self._lock:
            if not self._current(generation) or self._log is None:
                return
            try:
                kind = _LOG.get(event.type)
                if (not kind or event.catching_up is not False or event.status != "observed"
                        or not event.environment or event.environment != self._log.environment
                        or not self._fresh(event.time)):
                    return
                stamp = event.time.timestamp() if isinstance(event.time, datetime) else event.time
                if kind == "session_start" and ("log", kind, event.environment, stamp) not in self._seen:
                    self._pilot = None
                    self._airborne = False
                    self._last_nonpilot = self._last_arrival = None
                self._notice(kind, "game_log", ("log", kind, event.environment, stamp))
            except (AttributeError, TypeError, ValueError):
                return

    def _on_telemetry(self, generation, event):
        with self._lock:
            if not self._current(generation) or self._telemetry is None:
                return
            try:
                kind = _TELEMETRY.get(event.type)
                if (not kind or self._telemetry.available is not True
                        or self._telemetry.live is not True or not self._fresh(event.time)):
                    return
                self._notice(kind, "telemetry_derived", ("telemetry", kind, event.time))
            except (AttributeError, TypeError, ValueError):
                return

    def _on_state(self, generation, state):
        with self._lock:
            if not self._current(generation) or self._telemetry is None:
                return
            try:
                if (self._telemetry.available is not True or self._telemetry.live is not True
                        or not isinstance(state, Mapping)):
                    was_live = self._state_live
                    self._state_live = False
                    self._pilot = None
                    self._airborne = False
                    self._last_nonpilot = None
                    if was_live:
                        self._notice("telemetry_lost", "telemetry_state")
                    return
                self._state_live = True
                player = state.get("player")
                player = player if isinstance(player, Mapping) else {}
                locomotion, role = player.get("locomotion"), player.get("crew_role")
                vehicle = state.get("vehicle")
                if locomotion in ("on_foot", "eva"):
                    pilot = False
                elif locomotion == "seated" and role in ("crew", "gunner"):
                    pilot = False
                elif locomotion == "seated" and role == "pilot":
                    vehicle_type = vehicle.get("type") if isinstance(vehicle, Mapping) else None
                    pilot = (True if vehicle_type == "spaceship" else
                             False if vehicle_type in ("ground", "gravlev", "boat") else None)
                else:
                    pilot = None
                previous, self._pilot = self._pilot, pilot
                was_airborne = self._airborne
                self._airborne = pilot is True and vehicle.get("landed") is False
                if pilot is False:
                    self._last_nonpilot = self._clock()
                if pilot is True:
                    # The vehicle frame may arrive several seconds after seating.
                    recent_nonpilot = (self._last_nonpilot is not None
                                       and 0 <= self._clock() - self._last_nonpilot <= _MAX_AGE)
                    self._last_nonpilot = None
                    if previous is False or previous is None and recent_nonpilot:
                        self._notice("pilot_entered", "telemetry_state")
                    elif was_airborne and not self._airborne:
                        self._notice("flight_ended", "telemetry_state")
                elif previous is True and pilot is False:
                    self._notice("pilot_left", "telemetry_state")
                elif previous is True and pilot is None:
                    self._notice("telemetry_unknown", "telemetry_state")
            except (AttributeError, TypeError, ValueError):
                return
