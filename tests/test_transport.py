"""Local protocol tests. Only a temporary server with a dummy link is contacted."""

import asyncio
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from websockets.asyncio.server import serve

from wingman_navigation import transport as t


class TransportTests(unittest.TestCase):
    def test_reject_unknown_operations_and_truthy_strings(self):
        for panel, visible in (("clear", False), ("all", True), ("card", 1), ("route", None)):
            with self.assertRaises(ValueError):
                t.Display(panel, visible)
        self.assertFalse(t.Display("clear").matches({"route.active": False}))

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
    async def exchange(self, action=None, *, outcome="normal", current=lambda: True):
        self.calls = []
        finished = asyncio.Event()

        async def local(ws):
            hello = json.loads(await ws.recv())
            if hello != {"t": "hello", "app": t.APP, "token": "test-only"}:
                return
            await ws.send(json.dumps({"t": "welcome", "app": "VerseMFD", "module": t.ID, "port": port}))
            try:
                async for msg in ws:
                    request = json.loads(msg)
                    self.calls.append(request)
                    reply = dict(nonce=request["nonce"], v=1)
                    if request["t"] == "nav.read":
                        reply.update(t="nav.state", values={"link.connected": True,
                                     "overlay.route.available": True, "overlay.route.visible": False,
                                     "route.active": False})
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
            with patch.object(t, "read_link", return_value=t.Link(port, "test-only")), \
                    patch.object(t, "verify_peer") as verify:
                result = await t.request(action, current=current)
                verify.assert_called_once()
                self.assertEqual(verify.call_args.args[0], port)
                await asyncio.wait_for(finished.wait(), 2)
                return result

    async def test_read_and_confirm_against_new_snapshot(self):
        self.assertIs((await self.exchange())["link.connected"], True)
        result = await self.exchange(t.Display("route", False))
        self.assertEqual(result, "confirmed")
        self.assertEqual([r["t"] for r in self.calls], ["nav.display", "nav.read"])
        self.assertNotEqual(self.calls[0]["nonce"], self.calls[1]["nonce"])
        self.assertIs(self.calls[0]["visible"], False)
        self.assertEqual(await self.exchange(t.Display("clear")), "confirmed")
        self.assertEqual([r["t"] for r in self.calls], ["nav.clear", "nav.read"])

    async def test_no_retry_or_inferred_success(self):
        for mode, expected in (("no", "refused"), ("lost", "uncertain"), ("different", "uncertain")):
            self.assertEqual(await self.exchange(t.Display("clear"), outcome=mode), expected)
            self.assertEqual(len(self.calls), 1)
        self.assertEqual(await self.exchange(t.Display("clear"), current=lambda: False), "expired")
        self.assertFalse(self.calls)
