"""Wingman skill for player-directed navigation. Nothing polls in the background."""

import asyncio
import os
from pathlib import Path
import threading
import time

from skills.skill_base import Skill, tool

from . import destinations, navigation, setup, transport
from .direct import DirectCommand
from .local_voice import LocalVoice
from .orders import Intent, Orders, PAGES

_DELIVERED = "The navigation report was spoken locally. Do not infer or repeat it."
_INTERRUPTED = "Navigation audio stopped. Do not infer a reading or repeat the call."
_NAMES = {"mfd": "VerseMFD", "guide": "VerseGuide Desktop"}
_PAIR = ("In VerseMFD, review the VerseGuide add-on. Then approve the "
         "connection in VerseGuide Desktop.")
_RADAR = "verseguide:add?entry=verse-planetary-radar-x53fh&version=0.4.1"
_HELP = (
    "Type slash showlocation in game chat. In VerseGuide, pick a destination, "
    "choose Directions, then Send to VerseGuide Desktop."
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

    async def prepare(self):
        await super().prepare()
        path = Path(self.get_generated_files_dir()) / "instrument_voice"
        with self._guard:
            self._voice = LocalVoice(directory=path)
            self._closed = False

    async def unload(self):
        with self._guard:
            self._closed = True
            self._direct.release()
            self._orders = Orders()
            voice = self._voice
        if voice:
            await voice.close()
        await super().unload()

    async def on_add_user_message(self, message: str) -> None:
        with self._guard:
            if self._closed:
                return
            pilot = getattr(self.wingman, "name", "")
            self._orders.hear(message, pilot=pilot)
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
        "terrain, fix or status. Pass request for setup, apps, Planetary Radar, navigation "
        "overlays, opening a location or clearing a VerseGuide route. Only the pilot's words can change anything."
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
            if self._busy:
                self._orders.pending = None
                return "Navigation is busy. Please ask again shortly.", "Navigation is busy."
            self._busy = True

        def current():
            with self._guard:
                return not self._closed and self._orders.revision == revision

        try:
            if order.kind == "read":
                return await self._report(order.item, current)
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

    async def _report(self, topic, current):
        data = await transport.request()
        if data.get("link.connected") is not True:
            reply = _PAIR
            if await asyncio.to_thread(setup.local_api_status) is False:
                reply = "Enable Local API in VerseGuide Desktop settings."
            return reply, reply
        received = time.monotonic()
        text = navigation.report(topic, data, now_ms=time.time_ns() // 1_000_000)
        voice = self._voice
        if not current() or not voice:
            return _INTERRUPTED, ""

        def fresh():
            return current() and (voice.output_started or time.monotonic() - received < 2.5)

        # No route data in the tool result, model prompt or an external voice request.
        if await voice.speak(text, current=fresh, output=self.wingman.audio.output_device):
            return _DELIVERED, ""
        if not fresh():
            return _INTERRUPTED, ""
        message = "Check the selected audio output or read the VerseGuide display."
        return message, message

    async def _check_setup(self):
        status = await asyncio.to_thread(setup.setup_status)
        if status != setup.READY_TO_PAIR:
            return status
        if await asyncio.to_thread(setup.local_api_status) is False:
            return "In VerseGuide Desktop settings, enable Local API on this PC."
        data = await transport.request()
        if data.get("link.connected") is not True:
            return _PAIR
        if data.get("telemetry.live") is not True:
            return "Navigation connected. Waiting for Star Citizen telemetry."
        return "Navigation connected. Game telemetry is live."

    async def _act(self, order: Intent, current):
        kind, item = order.kind, order.item
        if kind == "setup":
            return await self._check_setup()
        if kind == "help":
            return _HELP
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
            data = await transport.request()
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
        result = await transport.request(action, current=current)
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
