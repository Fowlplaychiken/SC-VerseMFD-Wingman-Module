"""Short, authenticated, same-PC conversations with the official VerseMFD app."""

from __future__ import annotations

import asyncio
import ctypes
from contextlib import asynccontextmanager
from ctypes import wintypes
from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import struct
import threading

from .events import telemetry_access
from .setup import MARKET_CONTROLS, MARKET_FLIGHT, MARKET_NAV, navigation_module

try:
    # Custom dependencies are in the Wingman import path during skill loading.
    from websockets.asyncio.client import connect
except ImportError:
    connect = None

ID = "wingman-nav"
FAMILY = "VerseGuide.VerseMFD_3xejh9t981ba0"
APP = "Wingman Navigation"
CONTROLS = "wingman-controls"
FLIGHT = "wingman-flight"
_APPS = {ID: APP, CONTROLS: "Wingman Controls", FLIGHT: "Wingman Flight"}
_APPS.update({MARKET_CONTROLS: _APPS[CONTROLS], MARKET_FLIGHT: _APPS[FLIGHT], MARKET_NAV: APP})
PANELS = ("guide", "route", "card", "extra1", "extra2")
_MAX = 8192
_LOG = logging.Logger("wingman_navigation.private", level=logging.CRITICAL + 1)
_LOG.addHandler(logging.NullHandler())
_LOG.propagate = False


class NotReady(Exception):
    """Contains only a fixed message suitable for the installed user."""


class _Invalid(Exception):
    pass


@dataclass(frozen=True)
class Link:
    port: int
    token: str = field(repr=False)


def _check(ok):
    if not ok:
        raise _Invalid()


def _unique(items):
    out = {}
    for k, v in items:
        _check(k not in out)
        out[k] = v
    return out


def _invalid_number(_):
    raise _Invalid()


def _object(text):
    _check(type(text) is str and 0 < len(text) <= _MAX)
    data = json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_number)
    _check(type(data) is dict)
    return data


def read_link(module: str = ID) -> Link:
    """A local link is an app-owned capability. Never log it or run its start field."""
    _check(module in _APPS)
    base = Path(os.environ["LOCALAPPDATA"])
    _check(base.is_absolute())
    path = base
    try:
        for part in ("Packages", FAMILY, "LocalState", "links", module + ".json"):
            path /= part
            info = path.lstat()
            _check(not stat.S_ISLNK(info.st_mode) and
                   not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        _check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= _MAX)
        with path.open("rb") as f:
            desc = _object(f.read(_MAX + 1).decode("utf-8-sig"))
    except FileNotFoundError:
        if module in (FLIGHT, MARKET_FLIGHT):
            raise NotReady("Open VerseMFD and review Wingman Flight in Add-ons.") from None
        if module in (CONTROLS, MARKET_CONTROLS):
            raise NotReady("Open VerseMFD and review Wingman Controls in Add-ons.") from None
        raise NotReady("Open VerseMFD. In Add-ons, then Modules, review VerseGuide and Wingman Navigation.") from None
    _check(desc.get("app") == "VerseMFD" and desc.get("module") == module)
    port, token = desc.get("port"), desc.get("token")
    _check(type(port) is int and 29610 <= port <= 29629)
    _check(type(token) is str and re.fullmatch(r"[a-fA-F0-9]{32}", token))
    return Link(port, token)


def _owner_pid(server_port, client_port):
    # IPv4 TCP_TABLE_OWNER_PID_CONNECTIONS. Match the actual connected pair,
    # not an unrelated listener that previously held the same port.
    table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    table.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
                      wintypes.DWORD, ctypes.c_int, wintypes.DWORD]
    table.restype = wintypes.DWORD
    size = wintypes.DWORD()
    for _ in range(3):
        _check(size.value <= 8 * 1024 * 1024)
        buffer = ctypes.create_string_buffer(size.value) if size.value else None
        code = table(buffer, ctypes.byref(size), False, socket.AF_INET, 4, 0)
        if code == 122:  # The system-wide connection count can change between calls.
            continue
        _check(code == 0 and buffer is not None and len(buffer) >= 4)
        count, = struct.unpack_from("<I", buffer)
        _check(count * 24 + 4 <= len(buffer))
        for idx in range(count):
            state, local, lp, remote, rp, pid = struct.unpack_from("<I4sH2x4sH2xI", buffer, 4 + 24 * idx)
            if (state == 5 and local == remote == socket.inet_aton("127.0.0.1")
                    and socket.ntohs(lp) == server_port and socket.ntohs(rp) == client_port):
                return pid
        break
    raise _Invalid()


def verify_peer(server_port: int, client_port: int) -> None:
    """Only the Microsoft Store VerseMFD package may receive the saved token."""
    pid = _owner_pid(server_port, client_port)
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetPackageFamilyName.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR
    ]
    kernel.GetPackageFamilyName.restype = wintypes.LONG
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
    _check(handle)
    try:
        n = wintypes.UINT(128)
        buf = ctypes.create_unicode_buffer(n.value)
        _check(kernel.GetPackageFamilyName(handle, ctypes.byref(n), buf) == 0 and buf.value == FAMILY)
    finally:
        kernel.CloseHandle(handle)


async def _exchange(ws, kind, *, require_controls=False, **args):
    nonce = secrets.token_hex(16)
    await ws.send(json.dumps({"t": kind, "v": 1, "nonce": nonce, **args}))
    result = _object(await ws.recv())
    _check(type(result.get("v")) is int and result["v"] == 1 and result.get("nonce") == nonce)
    if kind == "nav.read":
        _check(result.get("t") == "nav.state" and type(result.get("values")) is dict)
        if type(result["values"].get("link.connected")) is not bool:
            # A blocked subscription and a missing upstream can both return
            # an empty snapshot. Neither is an explicit disconnect.
            raise NotReady(
                "VerseMFD isn't sharing navigation data. Check your account in VerseGuide Desktop "
                "under Connect, then check Wingman Navigation access in the Marketplace."
            )
        if require_controls and (type(result.get("controls")) is not int or result["controls"] != 2):
            raise NotReady("Update the navigation bridge and restart VerseMFD.")
        return result["values"]
    _check(result.get("t") == "nav.result" and result.get("status") in (
        "sent", "already", "refused", "unavailable", "uncertain"))
    return result["status"]


@dataclass(frozen=True)
class Display:
    panel: str
    visible: bool | None = None
    toggle: bool = False

    def __post_init__(self):
        if type(self.toggle) is not bool or type(self.panel) is not str:
            raise ValueError("Invalid navigation display request")
        if self.panel in PANELS + ("all",):
            valid = self.visible is None if self.toggle else type(self.visible) is bool
        else:
            valid = self.panel in ("clear", "last") and self.visible is None and not self.toggle
        if not valid:
            raise ValueError("Invalid navigation display request")

    def selected(self, values):
        if values.get("link.connected") is not True:
            return ()
        names = PANELS if self.panel == "all" else ("card" if self.panel == "last" else self.panel,)
        if any(type(values.get(f"overlay.{name}.available")) is not bool for name in names):
            return ()
        return tuple(name for name in names if values[f"overlay.{name}.available"])

    def matches(self, values):
        if values.get("link.connected") is not True:
            return False
        if self.panel == "clear":
            return values.get("route.active") is False
        names = self.selected(values)
        visible = True if self.panel == "last" else self.visible
        return bool(names) and visible is not None and all(
            values.get(f"overlay.{name}.visible") is visible for name in names
        )


class Declined(NotReady):
    """Do not keep asking a user who declined a native permission prompt."""


@asynccontextmanager
async def open_link(module: str | None = None):
    """Check the Store peer before hello. Long-lived controls only time out setup."""
    if module is None:
        module = await asyncio.to_thread(navigation_module)
        if module not in (ID, MARKET_NAV):
            raise NotReady("Check navigation setup. Use one verified Wingman Navigation add-on in VerseMFD.")
    _check(module in _APPS)
    sock = None
    try:
        if connect is None:
            raise NotReady("Reinstall the Wingman Navigation release with its dependencies.")
        async with asyncio.timeout(3.5) as startup:
            link = await asyncio.to_thread(read_link, module)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", link.port))
            await asyncio.to_thread(verify_peer, link.port, sock.getsockname()[1])
            async with connect(
                f"ws://127.0.0.1:{link.port}/", sock=sock, proxy=None, compression=None,
                max_size=_MAX, max_queue=2, ping_interval=None if module in (ID, MARKET_NAV) else 30, open_timeout=1.2,
                close_timeout=0.2, logger=_LOG,
            ) as ws:
                sock = None  # The WebSocket transport owns it now.
                await ws.send(json.dumps({"t": "hello", "app": _APPS[module], "token": link.token}))
                first = _object(await ws.recv())
                if first.get("t") == "denied":
                    raise Declined(f"Check {_APPS[module]} under VerseMFD Add-ons.")
                _check(first.get("t") == "welcome" and first.get("app") == "VerseMFD"
                       and first.get("module") == module and first.get("port") == link.port)
                startup.reschedule(None)
                yield ws
    finally:
        if sock is not None:
            sock.close()


_NAV_LINK = threading.Lock()


def _require_navigation(wingman, source):
    access = telemetry_access(wingman, source=source)
    if not access.allowed:
        raise NotReady(access.blocked)


async def request(action: Display | None = None, *, wingman, current=lambda: True, background=False,
                  source=None):
    _require_navigation(wingman, source)
    # VerseMFD accepts one connection per module, even across different Wingman
    # loops. A second connection must not displace an outstanding button receipt.
    deadline = asyncio.get_running_loop().time() + (0 if background else 1.5)
    while not _NAV_LINK.acquire(blocking=False):
        if asyncio.get_running_loop().time() >= deadline:
            raise NotReady("Navigation is busy. Please ask again shortly.")
        await asyncio.sleep(.025)
    try:
        _require_navigation(wingman, source)
        return await _request(action, wingman=wingman, current=current, source=source)
    finally:
        _NAV_LINK.release()


async def _request(action: Display | None, *, wingman, current, source):
    """Read once or dispatch once then verify. The credential never reaches an LLM."""
    dispatched = False
    try:
        async with asyncio.timeout(3.5), open_link() as ws:
            async def exchange(operation, **options):
                # Access can change while connecting, reading or waiting for a receipt.
                _require_navigation(wingman, source)
                answer = await _exchange(ws, operation, **options)
                _require_navigation(wingman, source)
                return answer

            if action is None:
                return await exchange("nav.read")
            _check(isinstance(action, Display))
            if not current():
                return "expired"
            selected = ()
            toggle = action.toggle
            if toggle or action.panel in ("all", "last"):
                before = await exchange("nav.read", require_controls=True)
                selected = action.selected(before)
                if not selected:
                    return "unavailable"
                if toggle:
                    # Resolve a toggle to one idempotent set. Never invert again after a lost receipt.
                    shown = [before.get(f"overlay.{name}.visible") for name in selected]
                    if any(type(value) is not bool for value in shown):
                        return "unavailable"
                    action = Display(action.panel, not any(shown))
                if not current():
                    return "expired"
            dispatched = True
            if action.panel == "clear":
                result = await exchange("nav.clear")
            elif action.panel == "last":
                result = await exchange("nav.recall")
            else:
                result = await exchange("nav.display", panel=action.panel, visible=action.visible)
            if result != "sent":
                return result
            # A command receipt proves only delivery, never a visible change.
            for delay in (.12, .26, .45, .50):
                if not current():
                    break
                await asyncio.sleep(delay)
                after = await exchange("nav.read")
                if selected and action.selected(after) != selected:
                    return "uncertain"
                if action.matches(after):
                    if toggle:
                        return "shown" if action.visible else "hidden"
                    return "confirmed"
            return "uncertain"
    except NotReady:
        if dispatched:
            return "uncertain"
        raise
    except ConnectionRefusedError:
        if not dispatched:
            raise NotReady("Open VerseMFD and check the Wingman Navigation add-on.") from None
        return "uncertain"
    except Exception:
        if dispatched:
            return "uncertain"
        raise NotReady("Navigation link unavailable. Check the two VerseMFD add-ons.") from None
