"""Player-directed navigation with optional controls on a paired VerseMFD."""

import asyncio
import os
from pathlib import Path
import threading
import time

from skills.skill_base import Skill, tool

from . import destinations, director, flight, navigation, panel_reports, position, setup, starmap, transport
from .direct import DirectCommand
from .events import SIMULATOR_PAUSED, native_live, source_pause, telemetry_access
from .local_voice import LocalVoice
from .orders import Intent, Orders, PAGES
from .tablet import Tablet

_DELIVERED = "The navigation report was spoken locally. Do not infer or repeat it."
_INTERRUPTED = "Navigation audio stopped. Do not infer a reading or repeat the call."
_NAMES = {"mfd": "VerseMFD", "guide": "VerseGuide Desktop"}
_PAIR = ("In VerseMFD, review the VerseGuide add-on. Then approve the "
         "connection in VerseGuide Desktop.")
_RADAR = "verseguide:add?entry=verse-planetary-radar-x53fh&version=0.4.1"
_TABLET_HELP = (
    "In VerseMFD, open Status, then Other devices. On the same trusted Wi-Fi, "
    "scan the display's QR code or open its address and enter the code. "
    "For Wingman panels, enable Tablet controls in this skill, allow Wingman Controls "
    "in VerseMFD Add-ons, then say check tablet controls."
)
_HELP = (
    "Say set my GPS to a place for the Starmap. For surface directions, "
    "select Directions in VerseGuide, then Send to VerseGuide Desktop."
)
_CONTROL = {
    "already": "That navigation card is already set.",
    "refused": "VerseMFD declined that display request.",
    "unavailable": "Check the VerseGuide connection and enable that overlay in Settings.",
    "expired": "That request expired.",
    "uncertain": "I couldn't verify that change. Check the display.",
}


def _open_page(item: str, *, saved=None) -> str:
    if os.name != "nt":
        return "Use VerseGuide Desktop on Windows."
    try:
        if saved is not None:
            url, step = destinations.resolve(item, saved)
            if url:
                os.startfile(url)
            return step
        if item == "radar_install":
            if not setup.app_version("guide"):
                return "Install VerseGuide Desktop first."
            # The published link opens VerseGuide's own review. It doesn't approve it.
            os.startfile(_RADAR)
            return "Review Planetary Radar in VerseGuide. In Settings, choose it under Extra overlay one, Card."
        os.startfile(PAGES[item])
    except (OSError, KeyError):
        return "Open VerseGuide and choose your destination or add-on."
    if item == "radar":
        return "Choose Verse Planetary Radar under Desktop add-ons."
    if item == "builder":
        return "VerseMFD panel builder opened."
    if item == "marketplace":
        return "VerseMFD Marketplace opened."
    if item == "navigation_listing":
        return "Wingman Navigation listing opened. Review it and choose whether to install and allow it."
    return "Choose a destination, then Directions and Send to VerseGuide Desktop."


class WingmanNavigation(Skill):
    def __init__(self, config, settings, wingman):
        super().__init__(config=config, settings=settings, wingman=wingman)
        self._guard = threading.Lock()
        self._orders = Orders()
        self._direct = DirectCommand()
        self._busy = False
        self._closed = False
        self._voice = None
        self._tablet = None
        self._flight_epoch = 0
        self._checks = position.PositionChecks(wingman, on_break=self._end_flight, speak=self._gps_notice)
        self._feed = None
        self._director = None

    async def prepare(self):
        await super().prepare()
        path = Path(self.get_generated_files_dir()) / "instrument_voice"
        with self._guard:
            self._voice = LocalVoice(directory=path)
            self._closed = False
        await self._configure_tablet()
        await self._configure_checks()

    async def update_config(self, new_config):
        await super().update_config(new_config)
        if self.is_prepared:
            await self._configure_tablet()
            await self._configure_checks()

    def _end_flight(self):
        # A seat change can begin and end between two guidance samples.
        # End this request even if the next sample looks identical.
        with self._guard:
            self._flight_epoch += 1
            if self._director:
                self._director.stop()

    async def _gps_notice(self, text, current):
        """Only requested GPS feedback, on the local instrument voice if there's no HUD."""
        voice = self._voice
        if not voice or voice.active:
            return

        def listening():
            return current() and not self.wingman.conversation.user_busy

        if listening():
            await voice.speak(text, current=listening, output=self.wingman.audio.output_device)

    async def _configure_checks(self):
        checks = self.retrieve_custom_property_value("position_checks", []) is True
        mode = self.retrieve_custom_property_value("director_mode", [])
        interval = self.retrieve_custom_property_value("gps_interval", [])
        seconds = {"15": 15, "30": 30, "60": 60}.get(str(interval), 0)
        observe = checks or mode in ("spoken", "visual") or bool(seconds)
        self._checks.configure(not self._closed and observe, reminders=checks, interval=seconds)
        with self._guard:
            old, self._director = self._director, None
            previous, self._feed = self._feed, None
        if old:
            await old.close()
        if previous:
            await previous.close()
        if observe:
            with self._guard:
                if self._closed or self._feed:
                    return
                feed = self._feed = flight.PilotFeed(
                    self.wingman, self._checks.notice, source=self._checks.source, sample=self._checks.sample)
            await feed.start()

    async def _configure_tablet(self):
        enabled = self.retrieve_custom_property_value("tablet_controls", []) is True
        preset = self.retrieve_custom_property_value("tablet_station", []) if enabled else ""
        chatter = enabled and self.retrieve_custom_property_value("tablet_chatter", []) is True
        with self._guard:
            old = self._tablet
            if old and enabled and (old.preset, old.allow_chatter) == (preset, chatter) and not self._closed:
                return
            self._tablet = None
        if old:
            await old.close()
        with self._guard:
            if not self._closed and enabled and self._tablet is None:
                self._tablet = Tablet(self.wingman, preset, allow_chatter=chatter)
                self._tablet.start()

    async def unload(self):
        with self._guard:
            self._closed = True
            self._direct.release()
            self._orders = Orders()
            voice = self._voice
            tablet, self._tablet = self._tablet, None
            feed, self._feed = self._feed, None
            session, self._director = self._director, None
        if session:
            await session.close()
        if feed:
            await feed.close()
        self._checks.close()
        if tablet:
            await tablet.close()
        if voice:
            await voice.close()
        await super().unload()

    async def on_add_user_message(self, message: str) -> None:
        with self._guard:
            if self._closed:
                return
            pilot = getattr(self.wingman, "name", "")
            self._orders.hear(message, pilot=pilot)
            if self._orders.current == Intent("gps_stop"):
                # A stop still works if a previous request is waiting on the bridge.
                self._checks.stop_auto()
            if position.is_position_shortcut(self.wingman, message, pilot):
                # The player's own Star Citizen Position command owns all input.
                # Observe only a later fix published by VerseGuide.
                self._direct.release()
                self._orders.current = None
                self._checks.expect_fix(position._now_ms())
                return
            if self._orders.current:
                self._checks.interrupt()
                if self._director and self._orders.current.kind in {
                    "director_stop", "gps", "destination", "clear"
                }:
                    self._director.stop()
            self._direct.release()
            if self._orders.current and self.retrieve_custom_property_value(
                "use_instant_navigation", []
            ) is True:
                try:
                    self._direct.offer(
                        getattr(self.wingman, "commands", None), message, self._orders.current,
                        self._orders.revision, self.verse_navigation_instant, pilot=pilot,
                    )
                except (AttributeError, ValueError, RuntimeError, TypeError, IndexError):
                    # Keep the normal tool available on older command interfaces.
                    self._direct.release()

    async def verse_navigation_instant(self, turn: int) -> str:
        """Respond once to the current pilot's explicit navigation request."""
        with self._guard:
            if (self._closed or type(turn) is not int or turn != self._direct.revision
                    or turn != self._orders.revision or self._orders.used):
                return "."
            self._direct.release()
        _, speech = await self._dispatch("request", expected_turn=turn)
        # Wingman acknowledges a period silently when audio was delivered locally.
        return speech or "."

    async def get_prompt(self):
        with self._guard:
            orders = self._orders
            if (self._closed or orders.used or not orders.current
                    or not 0 <= time.monotonic() - orders.started <= 15):
                return None
            topic = orders.current.item if orders.current.kind == "read" else "request"
        return (f"The pilot made one Wingman Navigation request. Call verse_navigation "
                f"once with topic '{topic}'. No other tools. Do not add a second reply.")

    @tool(name="verse_navigation", summarize=False, description=(
        "VerseGuide GPS via VerseMFD. Read course, heading, distance, arrival, eta, daylight, "
        "terrain, fix or status. Pass request for setup, tablet help, apps, Planetary Radar, navigation "
        "overlays, tablet controls, flight director advice, Auto GPS checks or setting a destination. "
        "An explicit GPS order picks a saved bookmark or the optional Starmap tool. "
        "Directions are sent from the website. Only the pilot's words can change anything."
    ))
    async def navigation_tool(self, topic: str = "request") -> tuple[str, str]:
        return await self._dispatch(topic)

    async def _dispatch(self, topic, *, expected_turn=None):
        with self._guard:
            revision = self._orders.revision
            if expected_turn is not None and expected_turn != revision:
                return _INTERRUPTED, ""
            self._direct.release()
            order = self._orders.take(topic)
            if self._closed or not order:
                return "No fresh navigation request. Do not repeat the call.", ""
            if order.kind == "gps_stop":
                stopped = self._checks.stop_auto()
                return stopped, stopped
            if self._busy:
                self._orders.pending = None
                return "Navigation is busy. Please ask again shortly.", "Navigation is busy."
            self._busy = True

        def current():
            with self._guard:
                return not self._closed and self._orders.revision == revision

        try:
            if order.kind == "panel":
                return await self._panel(order.item, current)
            if order.kind == "brief":
                return await self._report("brief", current)
            if order.kind == "read":
                return await self._report(order.item, current)
            if order.kind == "gps":
                result = await self._gps(order.item, current)
                return result if current() else (_INTERRUPTED, "")
            message = await self._act(order, current)
        except transport.NotReady as exc:
            message = str(exc)
        except Exception:
            # Never log requests, settings, link material, navigation data or raw OS errors.
            message = "Navigation couldn't verify the result. Please check the app."
        finally:
            with self._guard:
                self._busy = False
        if not current():
            return _INTERRUPTED, ""
        return message, message

    async def _gps(self, item, current):
        saved = self.retrieve_custom_property_value("bookmarks", []) or ""
        # Even an invalid or duplicate saved name is reserved. It must never
        # turn into live Starmap input when the pilot intended a bookmark.
        if destinations.bookmark(item, saved) is None and starmap.available(self.wingman):
            if not current():
                return _INTERRUPTED, ""
            pause = source_pause(self.wingman, self._checks.source)
            if pause:
                return pause, pause
            return await starmap.request_route(self.wingman, item)
        if not current():
            return _INTERRUPTED, ""
        line = await asyncio.to_thread(_open_page, item, saved=saved)
        return line, line

    def _access(self, *, hot=False):
        return telemetry_access(self.wingman, source=self._checks.source, hot=hot)

    async def _request(self, *args, **kwargs):
        return await transport.request(*args, wingman=self.wingman, source=self._checks.source, **kwargs)

    async def _panel(self, topic, current):
        """Match panel instruments on demand without reading another add-on or sending a command."""
        epoch, started = self._flight_epoch, time.monotonic()
        voice = self._voice

        def sample():
            if not current() or epoch != self._flight_epoch:
                return None
            access = self._access(hot=True)
            reader = access.native
            if reader is None or not native_live(reader):
                return None
            reading = panel_reports.read(topic, reader.state())
            if self._access(hot=True).native is None or not native_live(reader):
                return None
            return reading

        first = sample()
        if first is None:
            message = self._access(hot=True).blocked or "I can't confirm that panel from live flight instruments."
            return message, message
        if not voice:
            return _INTERRUPTED, ""
        checked = None

        def fresh():
            nonlocal checked
            now = time.monotonic()
            reader = self._access(hot=True).native
            if (not current() or epoch != self._flight_epoch or reader is None or not native_live(reader)
                    or (not voice.output_started and now - started >= 2.5)):
                return False
            # The player can leave the seat or change modes during speech. Recheck
            # the snapshot at most four times a second, only while reading aloud.
            if checked is None or now - checked >= 0.25:
                latest = sample()
                if latest is None or latest.context != first.context:
                    return False
                checked = now
            return True

        if await voice.speak(first.text, current=fresh, output=self.wingman.audio.output_device):
            return _DELIVERED, ""
        if not fresh():
            return _INTERRUPTED, ""
        message = "Check the audio output or read the instrument panel."
        return message, message

    async def _report(self, topic, current):
        epoch = self._flight_epoch
        data = self._checks.current(await self._request())
        if epoch != self._flight_epoch:
            return _INTERRUPTED, ""
        if data.get("link.connected") is not True:
            reply = _PAIR
            if await asyncio.to_thread(setup.local_api_status) is False:
                reply = "Enable Local API in VerseGuide Desktop settings."
            return reply, reply
        received = time.monotonic()
        now = time.time_ns() // 1_000_000
        text = (director.brief(data, now) if topic == "brief"
                else navigation.report(topic, data, now_ms=now))
        voice = self._voice
        if not current() or not voice:
            return _INTERRUPTED, ""

        def fresh():
            return (current() and epoch == self._flight_epoch and self._access(hot=True).allowed
                    and (voice.output_started or time.monotonic() - received < 2.5))

        # No route data in the tool result, model prompt or an external voice request.
        if await voice.speak(text, current=fresh, output=self.wingman.audio.output_device):
            return _DELIVERED, ""
        if not fresh():
            return _INTERRUPTED, ""
        message = "Check the selected audio output or read the VerseGuide display."
        return message, message

    async def _check_setup(self):
        if self._access().blocked == SIMULATOR_PAUSED:
            return SIMULATOR_PAUSED
        status = await asyncio.to_thread(setup.setup_status)
        if status != setup.READY_TO_PAIR:
            return status
        if await asyncio.to_thread(setup.local_api_status) is False:
            return "In VerseGuide Desktop settings, enable Local API on this PC."
        data = await self._request()
        if data.get("link.connected") is not True:
            return _PAIR
        if data.get("telemetry.live") is not True:
            return "Navigation connected. Waiting for Star Citizen telemetry."
        return "Navigation connected. Game telemetry is live."

    async def _director_command(self, kind, item, current):
        session = self._director
        if kind == "director_stop":
            if session:
                await session.close()
            return "Flight director off."
        if self._access(hot=True).blocked == SIMULATOR_PAUSED:
            if session:
                await session.close()
            return SIMULATOR_PAUSED
        if session and session.running:
            if self._feed and self._feed.current().cruising:
                return "Flight director active. You have control."
            await session.close()
            session = None
        if kind == "director_status":
            return "Flight director off."
        if session:
            await session.close()
        mode = self.retrieve_custom_property_value("director_mode", [])
        if mode not in ("spoken", "visual"):
            return "Choose HUD or voice in Flight director settings, or ask for an approach brief."
        if mode == "visual" and getattr(getattr(self.wingman, "hud", None), "info_enabled", False) is not True:
            return "Enable the Wingman info panel for visual cues."
        if mode == "spoken" and not self._voice:
            return "Navigation audio unavailable."
        with self._guard:
            feed, epoch = self._feed, self._flight_epoch
        if not feed or not feed.current().cruising:
            access = self._access()
            if access.blocked == SIMULATOR_PAUSED:
                return SIMULATOR_PAUSED
            check = "Wingman Flight in VerseMFD" if access.legacy else "Star Citizen telemetry in Wingman"
            return f"I need a live pilot seat in flight. Check {check}."
        height = int(item) if item else {
            "height_1000": 1000, "height_2000": 2000, "height_5000": 5000,
        }.get(self.retrieve_custom_property_value("director_height", []), 0)
        data = self._checks.current(await self._request())
        reading = director.read(data, position._now_ms())
        if not reading or reading.warning or not reading.steerable:
            return "I need a clear, current VerseGuide course. Check the heading guide."
        if height and reading.height is None:
            return "Destination height unavailable. Ask for an approach brief."
        if not current() or feed is not self._feed or not feed.current().cruising:
            return _CONTROL["expired"]
        with self._guard:
            if epoch != self._flight_epoch:
                return "Flight conditions changed. Check your course before restarting the director."
            if self._closed or self._orders.current != Intent(kind, item) or feed is not self._feed:
                return _CONTROL["expired"]
            self._director = director.Director(self.wingman, feed, self._checks, self._voice, mode, height)
            self._director.start()
        height_line = f" Reference {height} meters above destination." if height else ""
        return "Flight director advising." + height_line + " You have control."

    async def _act(self, order: Intent, current):
        kind, item = order.kind, order.item
        if kind in ("director_start", "director_stop", "director_status"):
            return await self._director_command(kind, item, current)
        if kind == "setup":
            return await self._check_setup()
        if kind == "gps_status":
            if not self._access(hot=True).allowed:
                return self._checks.stop_auto()
            return self._checks.status()
        if kind == "gps_start":
            access = self._access(hot=True)
            if access.blocked:
                return access.blocked
            with self._guard:
                if self._closed or self._orders.current is not order:
                    return _CONTROL["expired"]
                offered, message = self._checks.offer()
                if offered:
                    self._orders.pending = ("auto_gps", time.monotonic())
                return message
        if kind == "confirm" and item == "auto_gps":
            return await self._checks.confirm(current)
        if kind == "refresh":
            started, epoch = position._now_ms(), self._flight_epoch
            data = self._checks.current(await self._request())
            if not current() or epoch != self._flight_epoch:
                return "Flight state changed. Ask for a new GPS check."
            if (position.quality(data, position._now_ms()) == "needed"
                    and self._checks.expect_fix(started, data)):
                return position.fix_instructions(self.wingman)
            return position.summary(data)
        if kind == "help":
            return _TABLET_HELP if item == "tablet" else _HELP
        if kind == "install":
            if await asyncio.to_thread(setup.app_version, item):
                with self._guard:
                    if self._orders.current is order:
                        self._orders.pending = None
                return f"{_NAMES[item]} is installed. Say open {_NAMES[item]}."
            return f"To install the free Store app, say confirm install {_NAMES[item]}."
        if kind == "unmatched":
            return "No matching navigation confirmation is pending."
        if kind == "clear":
            return "Clear the current VerseGuide directions? Say confirm clear VerseGuide route."
        if not current():
            return _CONTROL["expired"]
        if kind == "confirm" and item in _NAMES:
            return await asyncio.to_thread(setup.install_app, item)
        if kind == "open":
            return await asyncio.to_thread(setup.open_app, item)
        if kind == "start":
            return await asyncio.to_thread(setup.open_navigation, current)
        if kind == "bridge":
            return await asyncio.to_thread(setup.install_bridge)
        if kind == "controls_install":
            return await asyncio.to_thread(setup.install_controls)
        if kind == "flight_install":
            response = await asyncio.to_thread(setup.install_flight)
            with self._guard:
                feed = self._feed
            if feed and current():
                await feed.start()
            return response
        if kind == "controls_status":
            with self._guard:
                if self._tablet:
                    return self._tablet.state
            return ("Turn on Tablet controls in the Wingman Navigation skill on one assistant. "
                    "For radio, enable SC Radio on that same assistant.")
        if kind == "update":
            return await asyncio.to_thread(setup.install_bridge, update=True)
        if kind == "radar":
            return await asyncio.to_thread(_open_page, "radar_install")
        if kind == "radar_status":
            item, hint = await asyncio.to_thread(
                setup.radar_setup, self.retrieve_custom_property_value("radar_slot", [])
            )
            if hint:
                return hint
            data = await self._request()
            if data.get("link.connected") is not True:
                return _PAIR
            key = "overlay." + item
            if data.get(key + ".available") is not True:
                return _CONTROL["unavailable"]
            shown = data.get(key + ".visible")
            if shown is True:
                return "Planetary Radar is visible."
            if shown is False:
                return "Planetary Radar is hidden. Try show Planetary Radar with the game in front."
            return "I can't verify radar visibility."
        if kind == "page":
            return await asyncio.to_thread(_open_page, item)
        if kind == "destination":
            saved = self.retrieve_custom_property_value("bookmarks", []) or ""
            return await asyncio.to_thread(_open_page, item, saved=saved)
        if kind == "confirm" and item == "clear":
            action = transport.Display("clear")
        elif kind == "recall":
            action = transport.Display("last")
        elif kind in ("show", "hide", "toggle"):
            if item == "radar":
                item, hint = await asyncio.to_thread(
                    setup.radar_setup, self.retrieve_custom_property_value("radar_slot", [])
                )
                if hint:
                    if kind == "hide" and item:
                        return "That radar overlay is already off in VerseGuide Desktop settings."
                    return hint
            action = (transport.Display(item, toggle=True) if kind == "toggle"
                      else transport.Display(item, kind == "show"))
        else:
            return _HELP
        result = await self._request(action, current=current)
        if result in ("confirmed", "shown", "hidden"):
            if action.panel == "clear":
                return "VerseGuide route cleared."
            if action.panel == "last":
                return "Location card visible."
            visible = result == "shown" if action.toggle else action.visible
            if action.panel == "all":
                return "Enabled navigation cards visible." if visible else "Enabled navigation cards hidden."
            return "Navigation card visible." if visible else "Navigation card hidden."
        if action.panel == "clear" and result == "unavailable":
            return "I couldn't confirm an active VerseGuide route."
        if action.panel == "all":
            if result == "already":
                return "Enabled navigation cards are already set."
            if result == "unavailable":
                return "Check that VerseGuide is connected and at least one card is enabled."
        if action.panel == "last" and result == "uncertain":
            return "I couldn't verify the location card. Try slash showlocation in game chat."
        return _CONTROL.get(result, _CONTROL["uncertain"])
