"""Local protocol tests. Only a temporary server with a dummy link is contacted."""

import asyncio
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from websockets.asyncio.server import serve

from wingman_navigation import transport as t


class TransportTests(unittest.TestCase):
    def test_reject_unknown_operations_and_truthy_strings(self):
        for panel, visible in (("clear", False), ("last", True), ("all", None), ("card", 1), ("route", None)):
            with self.assertRaises(ValueError):
                t.Display(panel, visible)
        self.assertFalse(t.Display("clear").matches({"route.active": False}))
        self.assertFalse(t.Display("all", False).matches({"link.connected": True}))
        with self.assertRaises(ValueError):
            t.Display("clear", toggle=True)
        with self.assertRaises(ValueError):
            t.Display("route", True, toggle=True)

    def test_descriptor_validation(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            path = Path(folder) / "Packages" / t.FAMILY / "LocalState/links/wingman-nav.json"
            with self.assertRaises(t.NotReady):
                t.read_link()
            path.parent.mkdir(parents=True)
            sample = dict(app="VerseMFD", module=t.ID, port=29610, token="a" * 32, start="ignored")
            path.write_text(json.dumps(sample), encoding="utf-8")
            self.assertEqual(t.read_link().port, 29610)
            self.assertNotIn("aaaa", repr(t.read_link()))
            for bad in (dict(module="other"), dict(port=29630), dict(port=True),
                        dict(token=123), dict(token="g" * 32)):
                path.write_text(json.dumps({**sample, **bad}), encoding="utf-8")
                with self.assertRaises(t._Invalid):
                    t.read_link()
            with self.assertRaises(t._Invalid):
                t._object('{"port":1,"port":2}')
            with self.assertRaises(t._Invalid):
                t._object('{"value":NaN}')

    @unittest.skipUnless(os.name == "nt", "Windows Store peer validation")
    def test_actual_tcp_pair_and_ordinary_python_is_not_the_mfd(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            addr = server.getsockname()
            with socket.create_connection(addr, timeout=2) as client, server.accept()[0]:
                ports = (addr[1], client.getsockname()[1])
                self.assertEqual(t._owner_pid(*ports), os.getpid())
                with self.assertRaises(t._Invalid):
                    t.verify_peer(*ports)


class LoopbackProtocol(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.host = NS(sc_telemetry=NS(released=False))

    async def exchange(self, action=None, *, outcome="normal", current=lambda: True, states=None,
                       module=t.ID, welcome=None):
        self.calls = []
        finished = asyncio.Event()

        async def local(ws):
            hello = json.loads(await ws.recv())
            if hello != {"t": "hello", "app": t.APP, "token": "test-only"}:
                return
            await ws.send(json.dumps({"t": "welcome", "app": "VerseMFD", "module": welcome or module, "port": port}))
            try:
                async for msg in ws:
                    request = json.loads(msg)
                    self.calls.append(request)
                    reply = dict(nonce=request["nonce"], v=1)
                    if request["t"] == "nav.read":
                        reply.update(t="nav.state", values={"link.connected": True,
                                     "overlay.route.available": True, "overlay.route.visible": False,
                                     "route.active": False})
                        if states:
                            reply.update(controls=2, values=states.pop(0))
                    elif outcome == "lost":
                        await ws.close()
                        break
                    else:
                        reply.update(t="nav.result", status="refused" if outcome == "no" else "sent")
                    if outcome == "different":
                        reply["nonce"] = "different"
                    await ws.send(json.dumps(reply))
            finally:
                finished.set()

        async with serve(local, "127.0.0.1", 0) as endpoint:
            port = endpoint.sockets[0].getsockname()[1]
            with patch.object(t, "navigation_module", return_value=module), \
                    patch.object(t, "read_link", return_value=t.Link(port, "test-only")) as read, \
                    patch.object(t, "verify_peer") as verify:
                result = await t.request(action, wingman=self.host, current=current)
                read.assert_called_once_with(module)
                verify.assert_called_once()
                self.assertEqual(verify.call_args.args[0], port)
                await asyncio.wait_for(finished.wait(), 2)
                return result

    async def test_native_access_off_or_unknown_never_opens_a_navigation_link(self):
        class Broken:
            @property
            def sc_telemetry(self):
                raise RuntimeError("reader unavailable")

        with patch.object(t, "open_link") as link:
            for host in (NS(), Broken(), NS(sc_telemetry=None), NS(sc_telemetry=NS(released=0)),
                         NS(sc_telemetry=NS(released=True, available=1)),
                         NS(sc_telemetry=NS(released=True, available=False, live=True))):
                for command in (None, t.Display("clear"), t.Display("last"), t.Display("route", True)):
                    with self.assertRaisesRegex(t.NotReady, "telemetry"):
                        await t.request(command, wingman=host, background=command is None)
            link.assert_not_called()

    async def test_revocation_discards_reply_and_never_retries_a_dispatched_change(self):
        reader = self.host.sc_telemetry = NS(released=True, available=True)
        original = t._exchange

        async def revoke(*args, **kwargs):
            answer = await original(*args, **kwargs)
            reader.available = False
            return answer

        with patch.object(t, "_exchange", revoke):
            with self.assertRaisesRegex(t.NotReady, "telemetry"):
                await self.exchange()
            reader.available = True
            with self.assertRaisesRegex(t.NotReady, "telemetry"):
                await self.exchange(t.Display("route", toggle=True), states=[{
                    "link.connected": True, "overlay.route.available": True, "overlay.route.visible": False,
                }])
            self.assertEqual([x["t"] for x in self.calls], ["nav.read"])
            reader.available = True
            self.assertEqual(await self.exchange(t.Display("route", True)), "uncertain")
            self.assertEqual([x["t"] for x in self.calls], ["nav.display"])
        reader.available = True
        self.assertTrue((await self.exchange())["link.connected"])

    async def test_marketplace_bridge_verifies_the_same_module_before_any_command(self):
        state = await self.exchange(module=t.MARKET_NAV)
        self.assertTrue(state["link.connected"])
        result = await self.exchange(t.Display("route", False), module=t.MARKET_NAV)
        self.assertEqual(result, "confirmed")
        with self.assertRaises(t.NotReady):
            await self.exchange(t.Display("route", False), module=t.MARKET_NAV, welcome=t.ID)
        self.assertEqual(self.calls, [])

    async def test_no_connection_to_a_stale_descriptor(self):
        for identity in ("", t.MARKET_FLIGHT, t.ID + "-unknown"):
            with patch.object(t, "navigation_module", return_value=identity), patch.object(t, "read_link") as read:
                with self.assertRaisesRegex(t.NotReady, "one verified"):
                    await t.request(t.Display("route", False), wingman=self.host)
                read.assert_not_called()

    async def test_read_and_confirm_against_new_snapshot(self):
        self.assertIs((await self.exchange())["link.connected"], True)
        result = await self.exchange(t.Display("route", False))
        self.assertEqual(result, "confirmed")
        self.assertEqual([r["t"] for r in self.calls], ["nav.display", "nav.read"])
        self.assertNotEqual(self.calls[0]["nonce"], self.calls[1]["nonce"])
        self.assertIs(self.calls[0]["visible"], False)
        self.assertEqual(await self.exchange(t.Display("clear")), "confirmed")
        self.assertEqual([r["t"] for r in self.calls], ["nav.clear", "nav.read"])

    async def test_group_toggle_uses_one_explicit_set_and_checks_the_same_overlays(self):
        before = {"link.connected": True, "overlay.route.available": True,
                  "overlay.route.visible": False, "overlay.guide.available": True,
                  "overlay.guide.visible": True, "overlay.card.available": False,
                  "overlay.extra1.available": False, "overlay.extra2.available": False}
        after = {**before, "overlay.guide.visible": False}
        toggle = t.Display("all", toggle=True)
        self.assertEqual(await self.exchange(toggle, states=[before, after]), "hidden")
        self.assertEqual([r["t"] for r in self.calls], ["nav.read", "nav.display", "nav.read"])
        self.assertEqual(self.calls[1]["panel"], "all")
        self.assertIs(self.calls[1]["visible"], False)
        changed = {**after, "overlay.route.available": False}
        self.assertEqual(await self.exchange(toggle, states=[before, changed]), "uncertain")
        self.assertEqual(sum(r["t"] == "nav.display" for r in self.calls), 1)
        visible = {**before, "overlay.route.visible": True}
        self.assertEqual(await self.exchange(toggle, states=[after, visible]), "shown")
        self.assertIs(self.calls[1]["visible"], True)
        self.assertEqual(await self.exchange(t.Display("all", False), states=[before, after]), "confirmed")

    async def test_recall_and_skip_if_unknown_changed_or_old(self):
        before = {"link.connected": True, "overlay.card.available": True}
        self.assertEqual(await self.exchange(t.Display("last"), states=[
            before, {**before, "overlay.card.visible": True}]), "confirmed")
        self.assertEqual([r["t"] for r in self.calls], ["nav.read", "nav.recall", "nav.read"])
        for action in (t.Display("card", toggle=True), t.Display("all", False)):
            self.assertEqual(await self.exchange(action, states=[before]), "unavailable")
            self.assertEqual([r["t"] for r in self.calls], ["nav.read"])
        with self.assertRaisesRegex(t.NotReady, "Update the navigation bridge"):
            await self.exchange(t.Display("last"))
        self.assertEqual([r["t"] for r in self.calls], ["nav.read"])
        alive = iter((True, False))
        result = await self.exchange(t.Display("last"), states=[before], current=lambda: next(alive))
        self.assertEqual(result, "expired")
        self.assertEqual([r["t"] for r in self.calls], ["nav.read"])

    async def test_withheld_data_is_not_a_disconnect_or_success(self):
        for state in ({}, {"link.connected": None}, {"link.connected": 1, "route.active": True}):
            with self.assertRaisesRegex(t.NotReady, "VerseGuide Desktop.*Connect.*Marketplace"):
                await self.exchange(states=[state])
            self.assertEqual([r["t"] for r in self.calls], ["nav.read"])
            with self.assertRaisesRegex(t.NotReady, "Marketplace"):
                await self.exchange(t.Display("route", toggle=True), states=[state])
            self.assertEqual([r["t"] for r in self.calls], ["nav.read"])
        self.assertEqual(await self.exchange(states=[{"link.connected": False}]), {"link.connected": False})
        self.assertEqual(await self.exchange(t.Display("clear"), states=[{}]), "uncertain")
        self.assertEqual([r["t"] for r in self.calls], ["nav.clear", "nav.read"])

    async def test_no_retry_or_inferred_success(self):
        for mode, expected in (("no", "refused"), ("lost", "uncertain"), ("different", "uncertain")):
            self.assertEqual(await self.exchange(t.Display("clear"), outcome=mode), expected)
            self.assertEqual(len(self.calls), 1)
        self.assertEqual(await self.exchange(t.Display("clear"), current=lambda: False), "expired")
        self.assertFalse(self.calls)
