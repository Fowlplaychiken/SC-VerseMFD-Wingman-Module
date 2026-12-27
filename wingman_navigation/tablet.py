"""Opt-in VerseMFD controls. A paired display may only use the fixed deck buttons."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import json
import re
import secrets
import threading
import time

from . import setup, tablet_actions, tablet_live, transport


_TAP = frozenset(("t", "v", "session", "seq", "action", "sentAt"))
_UNCONFIRMED = "Check Wingman. Result unconfirmed."
_STALE = "Tap expired. Check Wingman before trying again."
_STARTUP_CHECK = 5
_PROFILE_CHECK = 30


def _connected_status(enabled):
    names = [label for action, label in (("status", "SC Radio"), ("timers_status", "Enhanced Timers"),
                                         ("wilma_status", "Wailing Wilma"), ("chatter_status", "Radio Chatter"))
             if action in enabled]
    if not names:
        return ("Wingman Controls connected. Enable SC Radio, Enhanced Timers or Wailing Wilma "
                "on this same Wingman.")
    return "Wingman Controls connected. Available on this Wingman: " + ", ".join(names) + "."


async def _receive(ws, wingman, preset, *, allow_chatter=False, allow_tuner=False, allow_levels=False,
                   console=False, clock=time.time, dispatch=tablet_actions.dispatch, on_ready=None):
    """A new link invalidates all outstanding requests, including timed-out ones."""
    session = secrets.token_hex(16)
    capabilities = {"allow_chatter": allow_chatter, "allow_tuner": allow_tuner, "allow_levels": allow_levels}
    enabled = tablet_actions.supported(wingman, preset, **capabilities)
    await ws.send(json.dumps({
        "t": "controls.ready", "v": 1, "session": session, "enabled": enabled,
    }))
    if on_ready is not None:
        on_ready(enabled)
    refresh = {name: asyncio.Event() for name, action in tablet_live.SOURCES.items()
               if allow_tuner and action in enabled}
    if not refresh:
        return await _requests(ws, wingman, preset, session, enabled, capabilities, refresh, clock, dispatch, console)
    async with asyncio.TaskGroup() as group:
        readers = [group.create_task(tablet_live.watch(ws, wingman, session, name, event, clock, console=console))
                   for name, event in refresh.items()]
        try:
            await _requests(ws, wingman, preset, session, enabled, capabilities, refresh, clock, dispatch, console)
        finally:
            for task in readers:
                task.cancel()


async def _requests(ws, wingman, preset, session, enabled, capabilities, refresh, clock, dispatch, console):
    allow_chatter = capabilities["allow_chatter"]
    cursor = tablet_actions.StationCursor(native=console)
    last = 0
    stream = aiter(ws)
    recheck = _STARTUP_CHECK
    while True:
        # A channel can finish preparing the other skills after this handshake.
        # Check only the local registry during idle gaps. Changing the buttons
        # starts a fresh link. Never interrupt an action or resubmit a tap.
        incoming = asyncio.ensure_future(anext(stream, None))
        try:
            while not incoming.done():
                await asyncio.wait((incoming,), timeout=recheck)
                if not incoming.done():
                    recheck = _PROFILE_CHECK
                    if enabled != tablet_actions.supported(wingman, preset, **capabilities):
                        return
            frame = incoming.result()
        finally:
            if not incoming.done():
                incoming.cancel()
                with suppress(asyncio.CancelledError):
                    await incoming
        if frame is None:
            return
        tap = transport._object(frame)
        if (tap.keys() != _TAP or tap["t"] != "controls.tap"
                or type(tap["v"]) is not int or tap["v"] != 1
                or tap["session"] != session or type(tap["seq"]) is not int
                or not last + 1 == tap["seq"] <= 2**53 - 1
                or type(tap["sentAt"]) is not int or type(tap["action"]) is not str
                or tap["action"] not in enabled):
            # A bad frame ends this session. Never resynchronize around a missed effect.
            raise ValueError("Invalid control request")
        last = tap["seq"]
        reply = _STALE
        # The JS add-on and Wingman use the same PC clock, not the tablet clock.
        if -500 <= clock() * 1000 - tap["sentAt"] <= 2500:
            try:
                action = tap["action"]
                # A public stream may need SC Radio's resolver and an audio-start check.
                play = action in ("play_default", "personal_playlist", "station_tune") or (
                    action.startswith("station_") and action not in tablet_actions.TUNER
                )
                async with asyncio.timeout(38 if play else 6):
                    if action in tablet_actions.TUNER:
                        reply = await cursor.handle(wingman, action)
                    else:
                        if (not action.startswith(("timer", "wilma", "chatter"))
                                and action not in tablet_actions.VOLUME):
                            cursor.clear()
                        reply = (await tablet_live.status_reply(wingman, action)
                                 if tablet_live.family(action) in refresh else None)
                        if reply is None:
                            reply = await dispatch(wingman, action, preset, allow_chatter=allow_chatter)
            except Exception:
                reply = _UNCONFIRMED
        native_label = (console and tap["action"] in tablet_actions.TUNER and type(reply) is str
                        and 0 < len(reply) <= 72 and reply.isprintable())
        if (type(reply) is not str or not (native_label or re.fullmatch(r"[ -~]{1,72}", reply))
                or not reply.strip() or re.search(r"[<>{}\\]|://|(?:^|\s)/\w|\b[0-9a-fA-F]{32}\b", reply)):
            reply = _UNCONFIRMED
        await ws.send(json.dumps({
            "t": "controls.result", "v": 1, "session": session, "seq": last, "text": reply,
        }))
        event = refresh.get(tablet_live.family(tap["action"]))
        if event is not None:
            event.set()


class Tablet:
    """Own one cancellable session even if Wingman changes event loops between turns."""

    def __init__(self, wingman, preset="", *, allow_chatter=False):
        self.wingman = wingman
        self.preset = preset
        self.allow_chatter = allow_chatter is True
        self._stop = threading.Event()
        self._task = None
        self._thread = threading.Thread(target=self._run, name="WingmanControls", daemon=True)
        self.state = "Waiting for VerseMFD."

    def start(self):
        self._thread.start()

    def _ready(self, enabled):
        self.state = _connected_status(enabled)

    def _run(self):
        with suppress(asyncio.CancelledError):
            asyncio.run(self._serve())

    async def _serve(self):
        self._task = asyncio.current_task()
        delay = 1
        # Other skills on the same profile may still be registering their tools.
        if not self._stop.is_set():
            await asyncio.sleep(1)
        while not self._stop.is_set():
            try:
                installed = await asyncio.to_thread(setup.control_installation)
                if not installed:
                    self.state = await asyncio.to_thread(setup.controls_help)
                else:
                    async with transport.open_link(installed.module_id) as ws:
                        if self._stop.is_set():
                            return
                        delay = 1
                        await _receive(ws, self.wingman, self.preset, allow_chatter=self.allow_chatter,
                                       allow_tuner=installed.version in {"0.1.2", "0.1.3", "0.1.4", "0.1.5"},
                                       allow_levels=installed.version in {"0.1.3", "0.1.4", "0.1.5"},
                                       console=installed.version in {"0.1.4", "0.1.5"}, on_ready=self._ready)
                        self.state = "Waiting for VerseMFD."
            except transport.Declined:
                self.state = "Allow Wingman Controls under VerseMFD Add-ons, then reload your Wingman."
                return
            except transport.NotReady:
                self.state = ("Reinstall the full Wingman Navigation skill from the setup ZIP."
                              if transport.connect is None else
                              "Open VerseMFD on this PC and allow Wingman Controls under Add-ons.")
            except Exception:
                self.state = "Waiting for VerseMFD. Check Wingman Controls in Add-ons."
            if not self._stop.is_set():
                # Reconnect the transport only. No requests are stored or replayed.
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)

    async def close(self):
        self._stop.set()
        task = self._task
        if task and not task.done():
            with suppress(RuntimeError):
                task.get_loop().call_soon_threadsafe(task.cancel)
        if self._thread.is_alive():
            await asyncio.to_thread(self._thread.join, 2)
