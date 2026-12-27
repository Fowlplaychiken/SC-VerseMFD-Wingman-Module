"""Local pilot eligibility. Never establishes camera view or control authority."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import math
import threading
import time

from . import setup, transport
from .events import Notice, native_live, telemetry_access


@dataclass(frozen=True)
class Status:
    seat: str = "unknown"
    travel: str = "unknown"
    airborne: bool | None = None

    @property
    def cruising(self):
        return self.seat == "pilot" and self.travel == "normal" and self.airborne is True


_UNKNOWN = Status()
_KEYS = {"t", "v", "seq", "sentAt", "seat", "travel", "airborne"}


def decode(frame, *, expected, now_ms):
    data = transport._object(frame)
    if (data.keys() != _KEYS or data["t"] != "flight.state"
            or type(data["v"]) is not int or data["v"] != 1
            or type(data["seq"]) is not int or not (expected == data["seq"] <= 2**53 - 1)
            or type(data["sentAt"]) is not int or not -250 <= now_ms - data["sentAt"] <= 2000
            or data["seat"] not in ("pilot", "other", "unknown")
            or data["travel"] not in ("jump", "normal", "unknown")
            or data["airborne"] is not None and type(data["airborne"]) is not bool):
        raise ValueError("Invalid flight status")
    return Status(data["seat"], data["travel"], data["airborne"])


def _number(x):
    return type(x) in (int, float) and abs(x) < 1_000_000 and math.isfinite(x)


def from_core(core):
    try:
        if not native_live(core):
            return _UNKNOWN
        state = core.state()
        if not native_live(core):
            return _UNKNOWN
        vehicle, player, derived = state["vehicle"], state["player"], state["derived"]
        if (player["locomotion"] != "seated" or player["crew_role"] != "pilot"
                or vehicle["type"] != "spaceship" or derived["player_down"] is not False):
            return _UNKNOWN
        if derived["in_jump"] is True:
            return Status("pilot", "jump")
        if derived["in_jump"] is not False:
            return _UNKNOWN
        ins = vehicle["instruments"]
        altitude, radar = ins["altitude"], ins["radar_altitude"]
        if (derived["heading_valid"] is not True or derived["radar_valid"] is not True
                or not _number(altitude) or not _number(radar) or radar <= 0
                or altitude == radar or altitude < -100000):
            return Status("pilot", "normal")
        landed = vehicle.get("landed")
        return Status("pilot", "normal", not landed if type(landed) is bool else None)
    except Exception:
        return _UNKNOWN


class PilotFeed:
    """Fallback for hosts without the native reader. Only runs for the optional add-on."""

    def __init__(self, wingman, notify, *, clock=time.monotonic, source=None, sample=None):
        self.wingman = wingman
        self._notify = notify
        self._on_sample = sample
        self._clock = clock
        self._source = source
        self._stop = threading.Event()
        self._sample = (_UNKNOWN, float("-inf"))
        self._recent_other = float("-inf")
        self._lock = threading.Lock()
        self._task = self._thread = None

    def _access(self):
        return telemetry_access(self.wingman, source=self._source, hot=True)

    def current(self):
        access = self._access()
        if self._stop.is_set() or not access.legacy:
            with self._lock:
                self._sample = (_UNKNOWN, float("-inf"))
            if self._stop.is_set() or access.native is None:
                return _UNKNOWN
            status = from_core(access.native)
            return status if self._access().native is not None else _UNKNOWN
        with self._lock:
            state, received = self._sample
        return state if not self._stop.is_set() and 0 <= self._clock() - received < 2.5 else _UNKNOWN

    def _update(self, state):
        now = self._clock()
        active = not self._stop.is_set() and self._access().legacy
        with self._lock:
            previous, received = self._sample
            self._sample = (state, now) if active else (_UNKNOWN, float("-inf"))
        if not active:
            return
        if not 0 <= now - received < 2.5:
            if previous.seat == "pilot":
                self._notify(Notice("telemetry_lost", "versemfd"))
            previous = _UNKNOWN
            self._recent_other = float("-inf")
        if state.seat == "other":
            self._recent_other = now
        if previous == state:
            self._pulse(state)
            return
        kind = None
        if previous.seat == "pilot" and state.seat != "pilot":
            kind = "pilot_left" if state.seat == "other" else "telemetry_unknown"
        elif state.seat == "pilot" and state.travel == "jump" and previous.travel != "jump":
            kind = "jump_started"
        elif state.seat == "pilot" and state.travel == "normal":
            if previous.seat == "pilot" and previous.travel == "jump":
                kind = "jump_ended"
            elif 0 <= now - self._recent_other < 8:
                kind = "pilot_entered"
            self._recent_other = float("-inf")
        if not kind and previous.cruising and not state.cruising:
            kind = "flight_ended"
        if kind:
            self._notify(Notice(kind, "versemfd"))
        self._pulse(state)

    def _pulse(self, state):
        if self._on_sample:
            self._on_sample(state.seat == "pilot" and state.travel != "unknown", state.travel == "jump")

    async def start(self):
        if (self._stop.is_set() or not self._access().legacy
                or not await asyncio.to_thread(setup.flight_installed)):
            return
        with self._lock:
            if self._stop.is_set() or self._thread is not None:
                return
            self._thread = threading.Thread(
                target=self._run, name="WingmanFlight", daemon=True)
            self._thread.start()

    def _run(self):
        with suppress(asyncio.CancelledError):
            asyncio.run(self._serve())

    async def _serve(self):
        self._task = asyncio.current_task()
        delay = 1
        while not self._stop.is_set() and self._access().legacy:
            try:
                module_id = await asyncio.to_thread(setup.flight_module)
                if not module_id or self._stop.is_set() or not self._access().legacy:
                    return
                async with transport.open_link(module_id) as ws:
                    seq = 0
                    while not self._stop.is_set() and self._access().legacy:
                        async with asyncio.timeout(2.5):
                            message = await ws.recv()
                        if not self._access().legacy:
                            return
                        seq += 1
                        status = decode(message, expected=seq, now_ms=time.time_ns() // 1_000_000)
                        self._update(status)
                        delay = 1
            except transport.Declined:
                return
            except Exception:
                pass
            finally:
                self._recent_other = float("-inf")
                self._update(_UNKNOWN)
            if not self._stop.is_set():
                await asyncio.sleep(delay)
                delay = min(30, delay * 2)

    async def close(self):
        self._stop.set()
        task = self._task
        if task and not task.done():
            with suppress(RuntimeError):
                task.get_loop().call_soon_threadsafe(task.cancel)
        if self._thread and self._thread.is_alive():
            await asyncio.to_thread(self._thread.join, 2)
