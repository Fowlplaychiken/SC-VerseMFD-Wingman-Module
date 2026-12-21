"""Passive, single-flight advice. No aircraft controls, chat, timer or provider calls."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import threading
import time

from . import navigation as nav
from . import position, transport


@dataclass(frozen=True)
class Reading:
    distance: float
    drift: float
    bearing: int
    turn: float
    instruction: str
    height: float | None
    estimated: bool
    eta: float | None
    warning: str

    @property
    def near(self):
        # The conservative edge of the error circle must also be inside.
        return self.distance + self.drift < 500

    @property
    def steerable(self):
        return self.distance - self.drift > 500

    def line(self, phrase):
        return ("Estimated position. " if self.estimated else "") + phrase

    def elevation(self):
        if self.height is None:
            return ""
        if round(self.height) == 0:
            return "Destination at your altitude."
        where = "below" if self.height > 0 else "above"
        return f"Destination {nav._distance(abs(self.height))} {where}."

    def course(self):
        if self.near:
            return "Near the destination."
        if not self.steerable:
            return nav._REFRESH
        return f"{self.instruction} Heading {self.bearing} degrees."

    def brief(self):
        if self.warning:
            return self.warning
        if not self.near and not self.steerable:
            return nav._REFRESH
        # The standalone course report already includes the target heading.
        # Keep the multi-part approach call short enough for a moving aircraft.
        parts = ["Near the destination." if self.near else self.instruction]
        if not self.near:
            parts.append(f"{nav._distance(self.distance)} remaining.")
        parts.append(self.elevation())
        return self.line(" ".join(part for part in parts if part))


def read(data, now_ms):
    if (data.get("route.active") is not True or data.get("guide.state") != "steer"
            or position.quality(data, now_ms) not in ("recent", "tracking")):
        return None
    steering = nav._steering(data)
    distance = nav._number(data.get("guide.distance_m"), 0, nav._MAX_DISTANCE_M)
    drift = nav._number(data.get("guide.drift_m"), 0, nav._MAX_UNCERTAINTY_M)
    initial = nav._number(data.get("route.fix.uncertainty_m"), 0, nav._MAX_UNCERTAINTY_M)
    arrived, warn = data.get("guide.arrived"), data.get("guide.warning")
    if (steering is None or distance is None or type(arrived) is not bool
            or distance != 500 and arrived != (distance < 500)
            or type(warn) is not str or warn != "none" and warn not in nav._WARNING_TEXT
            or initial is None and drift is None):
        return None
    height = nav._number(data.get("guide.below_m"), -nav._MAX_DISTANCE_M, nav._MAX_DISTANCE_M)
    eta = nav._number(data.get("guide.eta_s"), 0, nav._MAX_DURATION_S)
    return Reading(distance, max(initial or 0, drift or 0), steering[1], data["guide.turn_deg"],
                   steering[2], height, data["guide.estimated"], eta, nav._WARNING_TEXT.get(warn, ""))


def brief(data, now_ms):
    current = read(data, now_ms)
    if current is not None:
        return current.brief()
    terrain = nav.report("terrain", data, now_ms=now_ms)
    if terrain in nav._WARNING_TEXT.values():
        return terrain
    return nav._UNAVAILABLE["course"]


class Cues:
    """Hysteresis, two observations and a quiet interval prevent repeated prompts."""

    def __init__(self, height=0):
        self._height = height
        self._pending = None
        self._called = set()
        self._last = float("-inf")
        self._last_warning = ""
        self._moving = None
        self._unchanged = None
        self.ended = False

    def observe(self, reading, now, *, free=True):
        if self.ended:
            return ""
        if reading is None:
            self.ended = True
            return ""
        if reading.warning:
            self._pending = None
            if self._last_warning != reading.warning and free:
                self._last_warning = reading.warning
                self._last = now
                return reading.warning
            return ""
        self._last_warning = ""
        marker = (reading.distance, reading.height, reading.turn, reading.bearing, reading.eta)
        if marker != self._moving:
            self._moving, self._unchanged = marker, now
        elif now - self._unchanged >= 15:
            # A heartbeat proves only that the other app is running.
            self.ended = True
            return ""

        if abs(reading.turn) <= 4:
            self._called.difference_update(("left", "right"))
        if self._height and reading.height is not None:
            band = max(100, self._height * .1)
            if abs(reading.height - self._height) <= band / 2:
                self._called.difference_update(("high", "low"))

        key = line = ""
        if reading.near:
            key, line = "arrival", "Near the destination."
        elif not reading.steerable:
            key, line = "uncertain", nav._REFRESH
        elif abs(reading.turn) >= 12:
            key = "left" if reading.turn < 0 else "right"
            line = reading.instruction
        elif (self._height and reading.height is not None
              and abs(reading.height - self._height) > max(100, self._height * .1)):
            key = "low" if reading.height < self._height else "high"
            # Relative to the destination. Never instruct a descent over unknown terrain.
            line = reading.elevation()
        if not key or key in self._called:
            if reading.steerable:
                for threshold in (1000, 5000, 20000):
                    if reading.distance + reading.drift <= threshold:
                        if threshold not in self._called:
                            key, line = threshold, f"{nav._distance(reading.distance)} remaining."
                        break
        if not key or key in self._called or key != self._pending:
            self._pending = key
            return ""
        if not free or now - self._last < (5 if key in ("arrival", "uncertain") else 30):
            return ""
        self._called.add(key)
        self._last = now
        if key in ("arrival", "uncertain"):
            self.ended = True
        return line if key == "uncertain" else reading.line(line)


class Director:
    """One requested advisory session, retired on loss of sources or an explicit stop."""

    def __init__(self, wingman, feed, checks, voice, mode, height):
        self.wingman, self.feed, self.checks = wingman, feed, checks
        self.voice, self.mode = voice, mode
        self.cues = Cues(height)
        self._stop = threading.Event()
        self._visual_until = 0.0
        self._task = None
        self._thread = threading.Thread(target=self._run, name="WingmanDirector", daemon=True)

    def start(self):
        self._thread.start()

    @property
    def running(self):
        return not self._stop.is_set() and self._thread.is_alive()

    def stop(self):
        self._stop.set()
        task = self._task
        if task and not task.done():
            with suppress(RuntimeError):
                task.get_loop().call_soon_threadsafe(task.cancel)

    async def close(self):
        self.stop()
        if self._thread.is_alive():
            await asyncio.to_thread(self._thread.join, 2)

    def _run(self):
        try:
            asyncio.run(self._serve())
        except (Exception, asyncio.CancelledError):
            # No reconnect or automatic re-arm after any interpreter or link failure.
            pass
        finally:
            self._stop.set()

    def _eligible(self):
        return not self._stop.is_set() and self.feed.current().cruising

    def _quiet(self):
        return self.wingman.conversation.user_busy is False and not self.voice.active

    async def _serve(self):
        self._task = asyncio.current_task()
        try:
            await self._advise()
        finally:
            # Keep the timed arrival card. Retire an unexpired course cue
            # immediately on a stop, lost data or a change of flight.
            if self._visual_until > time.monotonic() and (self._stop.is_set() or not self.cues.ended):
                with suppress(Exception):
                    await self.wingman.hud.remove_info("Flight director")

    async def _advise(self):
        expires = time.monotonic() + 1800
        while self._eligible() and not self.cues.ended and time.monotonic() < expires:
            await asyncio.sleep(1.5)
            if not self._eligible():
                return
            if self.wingman.conversation.user_busy:
                continue
            try:
                async with asyncio.timeout(2):
                    data = self.checks.current(await transport.request(
                        wingman=self.wingman, background=True, source=getattr(self.checks, "source", None)))
            except transport.NotReady:
                return
            current = read(data, position._now_ms())
            if current is None or not self._eligible():
                return
            sampled = time.monotonic()
            line = self.cues.observe(current, sampled, free=self._quiet())
            if not line:
                continue
            if self.mode == "visual":
                if not self._eligible() or not await self.wingman.hud.add_info("Flight director", line, duration=7):
                    return
                self._visual_until = time.monotonic() + 7
            elif self.mode == "spoken":
                def active():
                    return (self._eligible() and not self.wingman.conversation.user_busy
                            and (self.voice.output_started or time.monotonic() - sampled < 2.5))

                if not await self.voice.speak(line, current=active, output=self.wingman.audio.output_device):
                    return
