"""Local link integration tests with a disposable peer and a simulated pilot."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

import pytest
from websockets.asyncio.server import serve

import build
from wingman_navigation import setup, tablet, transport
from wingman_navigation.orders import Intent, parse


def _pilot():
    def owner(name):
        return {"sc_radio_control": "ScRadio", "get_timer_status": "EnhancedTimers"}.get(name)

    async def invoke(name, args):
        return SimpleNamespace(skill=owner(name), response="SC Radio is idle.")

    return SimpleNamespace(tools=SimpleNamespace(
        source=owner, has=lambda name: bool(owner(name)), invoke=AsyncMock(side_effect=invoke)
    ))


def _tap(session, seq=1, **options):
    return {
        "t": "controls.tap", "v": 1, "session": session, "seq": seq, "action": "status",
        "sentAt": 200000, **options,
    }


class Socket:
    def __init__(self, *taps):
        self.taps, self.sent = taps, []

    async def send(self, data):
        self.sent.append(json.loads(data))

    async def __aiter__(self):
        for tap in self.taps:
            yield json.dumps(tap(self.sent[0]["session"]))


@pytest.mark.parametrize("identity", (transport.CONTROLS, setup.MARKET_CONTROLS))
def test_fresh_single_tap_reaches_the_correct_skill_via_a_real_websocket(identity):
    pilot = _pilot()

    async def exercise():
        messages = []

        async def peer(ws):
            messages.append(json.loads(await ws.recv()))
            await ws.send(json.dumps({"t": "welcome", "app": "VerseMFD", "module": identity, "port": port}))
            ready = json.loads(await ws.recv())
            messages.append(ready)
            await ws.send(json.dumps(_tap(ready["session"])))
            messages.append(json.loads(await ws.recv()))

        async with serve(peer, "127.0.0.1", 0, compression=None) as app:
            port = app.sockets[0].getsockname()[1]
            with patch.object(transport, "read_link", return_value=transport.Link(port, "dummy")) as link, \
                    patch.object(transport, "verify_peer") as verify:
                async with transport.open_link(identity) as ws:
                    await tablet._receive(ws, pilot, "", clock=lambda: 200)
            link.assert_called_once_with(identity)
            verify.assert_called_once()
        hello, ready, result = messages
        assert hello == {"t": "hello", "app": "Wingman Controls", "token": "dummy"}
        assert "status" in ready["enabled"] and "wilma_status" not in ready["enabled"]
        assert result == {"t": "controls.result", "v": 1, "seq": 1,
                          "session": ready["session"], "text": "Radio: idle"}

    asyncio.run(exercise())
    pilot.tools.invoke.assert_awaited_once_with("sc_radio_control", {"action": "status"})


@pytest.mark.parametrize("change", [
    {"session": "stale"}, {"v": True}, {"seq": True}, {"seq": 2}, {"action": "wilma_status"},
    {"action": "set_timer"}, {"args": {}}, {"command": "send_key"}, {"sentAt": False},
])
def test_invalid_controls_never_reach_a_tool(change):
    ws, pilot = Socket(lambda session: {**_tap(session), **change}), _pilot()
    with pytest.raises(ValueError):
        asyncio.run(tablet._receive(ws, pilot, "", clock=lambda: 200))
    pilot.tools.invoke.assert_not_awaited()


def test_skills_loaded_after_connect_get_a_fresh_handshake_without_a_phantom_tap(monkeypatch):
    class LateRegistration(Socket):
        async def __aiter__(self):
            pilot.tools.source = lambda n: "WailingWilma" if n == "wilma_status" else None
            pilot.tools.has = lambda n: n == "wilma_status"
            try:
                await asyncio.Event().wait()
            finally:
                self.closed = True
            yield "unreachable"

    async def exercise():
        monkeypatch.setattr(tablet, "_STARTUP_CHECK", .005)
        first = LateRegistration()
        await asyncio.wait_for(tablet._receive(first, pilot, ""), 1)
        assert first.closed and len(first.sent) == 1
        assert "status" in first.sent[0]["enabled"]
        second = Socket()
        await tablet._receive(second, pilot, "")
        assert second.sent[0]["session"] != first.sent[0]["session"]
        assert second.sent[0]["enabled"] == ["wilma_status"]
        pilot.tools.invoke.assert_not_awaited()

    pilot = _pilot()
    asyncio.run(exercise())


def test_replay_and_expiry_never_repeat_a_tap():
    ws = Socket(lambda s: _tap(s, 1, sentAt=197499), lambda s: _tap(s, 2, sentAt=200501),
                lambda s: _tap(s, 3), lambda s: _tap(s, 3))
    pilot = _pilot()
    with pytest.raises(ValueError):
        asyncio.run(tablet._receive(ws, pilot, "", clock=lambda: 200))
    assert [m["text"] for m in ws.sent[1:]] == [tablet._STALE, tablet._STALE, "Radio: idle"]
    pilot.tools.invoke.assert_awaited_once()


@pytest.mark.parametrize("result", [TimeoutError(), "https://personal.example/", "\n", "ab" * 16])
def test_timeout_or_untrusted_response_is_not_logged_or_retried(result):
    handler = AsyncMock(side_effect=result) if isinstance(result, Exception) else AsyncMock(return_value=result)
    ws = Socket(_tap)
    asyncio.run(tablet._receive(ws, _pilot(), "", clock=lambda: 200, dispatch=handler))
    assert ws.sent[1]["text"] == tablet._UNCONFIRMED
    handler.assert_awaited_once()


def test_connected_status_describes_this_assistants_actual_skills_only():
    worker = tablet.Tablet(_pilot())
    ws = Socket()
    asyncio.run(tablet._receive(ws, worker.wingman, "", on_ready=worker._ready))
    assert ws.sent[0]["t"] == "controls.ready"
    assert "SC Radio, Enhanced Timers" in worker.state and "Wilma" not in worker.state
    worker._ready([])
    assert "connected" in worker.state and "same Wingman" in worker.state
    worker.wingman.tools.invoke.assert_not_awaited()


@pytest.mark.skipif(os.name != "nt", reason="Windows module discovery")
def test_controls_help_distinguishes_missing_unrecognized_and_duplicate_installations(tmp_path, monkeypatch):
    modules = tmp_path / "modules"
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda _: None)
    assert "Microsoft Store" in setup.controls_help()
    monkeypatch.setattr(setup, "app_version", lambda _: "1.3.1.0")
    assert "Install Wingman Controls" in setup.controls_help()
    assert not modules.exists()
    (modules / setup.MARKET_CONTROLS).mkdir(parents=True)
    assert "verify" in setup.controls_help()
    (modules / "wingman-controls").mkdir()
    assert "Two copies" in setup.controls_help()
    assert str(tmp_path) not in setup.controls_help()


def test_worker_exits_on_profile_unload_without_an_app():
    async def exercise():
        worker = tablet.Tablet(_pilot())
        worker.start()
        await asyncio.sleep(0.01)
        await worker.close()
        assert not worker._thread.is_alive()

    asyncio.run(exercise())


def test_explicit_navigation_intents_do_not_overrule_normal_map_requests():
    assert parse("Install Wingman Controls.") == Intent("controls_install")
    assert parse("Install Wingman Flight.") == Intent("flight_install")
    assert parse("Don't install Wingman Flight.") is None
    assert parse("Install Wingman Flight and fly to Crusader") is None
    assert parse("Check tablet controls.") == Intent("controls_status")
    assert parse("Why does VerseMFD say open Wingman?") == Intent("controls_status")
    assert parse("Why is my radio panel offline?") == Intent("controls_status")
    assert parse("Open the Verse M F D panel builder.") == Intent("page", "builder")
    assert parse("Set my GPS to Port Tressler in VerseGuide") == Intent("destination", "port tressler")
    assert parse("Set my Verse Guide G P S to home") == Intent("destination", "home")
    assert parse("Navigate to Levski with VerseGuide.") == Intent("destination", "levski")
    for bad in ("Plot a route to Levski", "Don't set my GPS to home", "Set my GPS to home and land",
                "Install Wingman Controls then turn on the radio"):
        assert parse(bad) is None


@pytest.mark.skipif(os.name != "nt", reason="Windows Store filesystem checks")
def test_voice_only_flight_install_preserves_modified_files_and_other_permissions(monkeypatch, tmp_path):
    modules = tmp_path / "modules"
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda name: "1.0.12.0")
    assert not setup.flight_installed()
    assert "Restart" in setup.install_flight()
    assert setup.flight_installed() and not setup.controls_installed()
    assert "is installed" in setup.install_flight()
    assert {p.name for p in modules.iterdir()} == {"wingman-flight"}
    script = modules / "wingman-flight/main.js"
    script.write_text("other")
    assert not setup.flight_installed()
    assert "left it alone" in setup.install_flight()
    assert script.read_text() == "other"


@pytest.mark.skipif(os.name != "nt", reason="Windows Store filesystem checks")
def test_controls_install_is_exact_and_preserves_unknown_modules(monkeypatch, tmp_path):
    modules = tmp_path / "modules"
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda name: "1.0.12.0")
    assert not setup.controls_installed()
    assert "Restart" in setup.install_controls()
    assert setup.controls_installed()
    assert "is installed" in setup.install_controls()
    panel = modules / "wingman-controls/panels/controls/panel.json"
    panel.write_text("other")
    assert not setup.controls_installed()
    assert "left it alone" in setup.install_controls()
    assert panel.read_text() == "other"
    shutil.copyfile(setup._CONTROL_BUNDLE / "panels/controls/panel.json", panel)
    (panel.parent / "extra.js").write_text("other")
    assert not setup.controls_installed()


@pytest.mark.skipif(os.name != "nt", reason="Windows Store filesystem checks")
def test_original_controls_keep_their_grant_until_review(monkeypatch, tmp_path):
    modules = tmp_path / "modules"
    old = modules / "wingman-controls"
    old.mkdir(parents=True)
    item = old / "main.js"
    item.write_bytes(b"previous reviewed version")
    import hashlib
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda name: "1.0.12.0")
    monkeypatch.setattr(setup, "_ORIGINAL_CONTROL_PINS", {"main.js": hashlib.sha256(item.read_bytes()).hexdigest()})
    assert setup.controls_installed()
    assert "review Wingman Controls" in setup.install_controls()
    assert item.read_bytes() == b"previous reviewed version"
    item.write_bytes(b"unrelated version")
    assert not setup.controls_installed()
    assert "left it alone" in setup.install_controls()


def test_native_import_includes_only_the_display_and_our_pinned_controls(tmp_path, monkeypatch):
    root = Path(build.SKILL)
    files = {"wingman-controls/" + name: (root / "wingman-controls" / name).read_bytes()
             for name in setup._CONTROL_PINS}
    files["wingman-controls/LICENSE"] = (build.ROOT / "LICENSE").read_bytes()
    monkeypatch.setattr(build, "payload", lambda wheel: {**files, "main.py": b"ignore"})
    with ZipFile(build.build_display(b"", tmp_path)) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {"vmfd.json", "mfds/flight-deck.json", *build.station_files()} | {"modules/" + k for k in files}
        manifest = json.loads(z.read("vmfd.json"))
        layout = json.loads(z.read("mfds/flight-deck.json"))
        assert manifest["kind"] == "mfd" and manifest["format"] == 1
        assert manifest["id"] == "flight-deck" and manifest["name"] == layout["mfd"]["name"]
        assert {n["id"] for n in manifest["needs"]} == {"verseguide", "fleetyards", layout["mfd"]["look"]["theme"]}
        if os.name == "nt":
            z.extractall(tmp_path)
            assert setup._verified_controls(tmp_path / "modules" / "wingman-controls")


@pytest.mark.skipif(os.name != "nt", reason="Windows module discovery")
@pytest.mark.parametrize("published", [False, True])
@pytest.mark.parametrize("version", ["0.1.2", "0.1.3", "0.1.4"])
def test_older_verified_controls_keep_their_own_capabilities(tmp_path, monkeypatch, published, version):
    modules = tmp_path / "modules"
    name = setup.MARKET_CONTROLS if published else "wingman-controls"
    module = modules / name
    module.mkdir(parents=True)
    (module / "main.js").write_bytes(b"prior release")
    import hashlib
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    key = ("_MARKET_" if published else "_LOCAL_") + version.replace(".", "") + "_PINS"
    monkeypatch.setattr(setup, key,
                        {"main.js": hashlib.sha256(b"prior release").hexdigest()})
    assert setup.control_installation() == setup.InstalledModule(name, version)
    (module / "main.js").write_bytes(b"changed")
    assert setup.control_installation() is None
