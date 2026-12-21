"""Synthetic flight status and lifecycle checks. No live connections or game access."""

import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace as NS

import pytest

from wingman_navigation import flight as f, setup, transport
from wingman_navigation.events import LiveSource, Notice


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "wingman_navigation" / "wingman-flight"
PILOT = f.Status("pilot", "normal", True)
OTHER = f.Status("other", "normal", True)
UNKNOWN = f.Status()


def frame(**changes):
    return json.dumps(dict(t="flight.state", v=1, seq=1, sentAt=10000,
                           seat="pilot", travel="normal", airborne=True) | changes)


class Core:
    released = available = live = True

    def __init__(self):
        self.data = {
            "player": {"locomotion": "seated", "crew_role": "pilot"},
            "vehicle": {"type": "spaceship", "landed": False,
                        "instruments": {"altitude": 420, "radar_altitude": 120}},
            "derived": {"player_down": False, "in_jump": False,
                        "heading_valid": True, "radar_valid": True},
        }

    def state(self):
        return self.data


class Wingman:
    def __init__(self, core=None):
        self.sc_telemetry = core if core is not None else NS(released=False)


def test_real_javascript_module_frames_decode():
    script = r'''
const fs = require("node:fs"), vm = require("node:vm");
let link, state; const out = [];
const vmfd = {app: {status: () => ({game:{running:true}, telemetry:{source:"local",connected:true,live:true}})},
  subscribe: () => true, onLink: f => link=f, onState: f => state=f,
  onApp: () => {}, onTick: () => {}, onShutdown: () => {},
  link: {send: x => {out.push(x); return true;}}};
class Clock extends Date {static now() {return 10000;}}
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), {vmfd, Date:Clock});
link({type:"open", id:1, local:true, hello:{app:"Wingman Flight"}});
state({"game.state":"IN_GAME", "game.menu_open":false, "actor.state.crew_role":"PILOT",
  "actor.state.locomotion":"SEATED", "vehicle.state.type":"SPACESHIP",
  "vehicle.state.quantum_travel.state":"IDLE", "vehicle.state.flight.state.is_landed":false,
  "vehicle.state.flight.instruments.radar_altitude":120, "vehicle.state.flight.instruments.altitude":420});
process.stdout.write(JSON.stringify(out));
'''
    result = subprocess.run(["node", "-e", script, str(MODULE / "main.js")],
                            capture_output=True, text=True, check=True, timeout=10)
    messages = json.loads(result.stdout)
    assert len(messages) == 2
    assert [f.decode(json.dumps(m), expected=i, now_ms=10000)
            for i, m in enumerate(messages, 1)] == [UNKNOWN, PILOT]


@pytest.mark.parametrize("changes", [
    {"seq": True}, {"seq": 2}, {"v": True}, {"v": 2}, {"sentAt": 7999},
    {"sentAt": 10251}, {"seat": "captain"}, {"travel": "warp"},
    {"airborne": 1}, {"extra": "ignored?"}, {"t": "other"},
])
def test_reject_bad_or_stale_frames(changes):
    with pytest.raises((ValueError, transport._Invalid)):
        f.decode(frame(**changes), expected=1, now_ms=10000)


def test_only_normal_airborne_pilot_cruises():
    assert PILOT.cruising
    for state in (UNKNOWN, OTHER, f.Status("pilot", "jump", True),
                  f.Status("pilot", "normal", False), f.Status("pilot", "normal", None)):
        assert not state.cruising


def test_native_association_and_no_fallback_when_native_stale():
    core = Core()
    feed = f.PilotFeed(Wingman(core), lambda _: None, clock=lambda: 10)
    feed._sample = PILOT, 10
    assert feed.current() == PILOT
    for section, key, value in (("player", "crew_role", "crew"),
                                ("player", "locomotion", "on_foot"),
                                ("vehicle", "type", "ground"),
                                ("derived", "player_down", True),
                                ("derived", "in_jump", None)):
        previous = core.data[section][key]
        core.data[section][key] = value
        assert feed.current() == UNKNOWN
        core.data[section][key] = previous
    core.live = False
    assert feed.current() == UNKNOWN
    core.live = True
    core.data["derived"]["in_jump"] = True
    assert feed.current() == f.Status("pilot", "jump")


def test_native_unknown_landed_is_not_confirmed_landed():
    core = Core()
    core.data["vehicle"]["landed"] = None
    assert f.from_core(core).airborne is None


def test_pilot_feed_discards_state_if_cockpit_takes_over_during_read():
    now = [0.]
    core = Core()
    core.answering = True
    host = Wingman(core)
    host.sc_gamelog = NS(environment="LIVE")
    source = LiveSource(clock=lambda: now[0])
    feed = f.PilotFeed(host, lambda _: None, source=source)
    assert feed.current().cruising

    def switched():
        host.sc_gamelog.environment = "SIMULATOR"
        return core.data

    core.state = switched
    assert feed.current() == UNKNOWN
    host.sc_gamelog.environment = "LIVE"
    del core.state
    assert feed.current() == UNKNOWN
    now[0] += 8
    assert feed.current() == PILOT
    core.answering = False
    assert feed.current() == UNKNOWN


def test_entry_requires_recent_nonpilot_even_across_unknown():
    now = [10.0]
    notices = []
    feed = f.PilotFeed(Wingman(), notices.append, clock=lambda: now[0])
    feed._update(PILOT)
    assert notices == []  # Startup has no prior nonpilot observation.
    feed._update(OTHER)
    feed._update(UNKNOWN)
    now[0] += 1
    feed._update(PILOT)
    assert notices[-1] == Notice("pilot_entered", "versemfd")
    feed._update(f.Status("pilot", "jump"))
    feed._update(PILOT)
    assert [n.kind for n in notices] == ["pilot_left", "pilot_entered", "jump_started", "jump_ended"]
    feed._update(OTHER)
    now[0] += 9
    assert feed.current() == UNKNOWN
    feed._update(PILOT)
    assert notices[-1].kind != "pilot_entered"


def test_unavailable_native_reader_cannot_use_a_flight_link_or_cached_pilot(monkeypatch):
    host = Wingman()
    notices = []
    feed = f.PilotFeed(host, notices.append)
    feed._update(PILOT)
    assert feed.current() == PILOT
    core = host.sc_telemetry = Core()
    core.available = False
    monkeypatch.setattr(setup, "flight_module", lambda: pytest.fail("opened fallback"))
    monkeypatch.setattr(setup, "flight_installed", lambda: pytest.fail("started fallback"))
    asyncio.run(feed.start())
    asyncio.run(feed._serve())
    assert feed.current() == UNKNOWN
    feed._update(OTHER)
    assert not notices and feed.current() == UNKNOWN
    core.available = True
    assert feed.current() == PILOT
    core.released = False
    assert feed.current() == UNKNOWN


def test_startup_jump_invalidates_guidance():
    notices = []
    feed = f.PilotFeed(Wingman(), notices.append)
    feed._update(f.Status("pilot", "jump"))
    assert notices == [Notice("jump_started", "versemfd")]


def test_fallback_expiry_and_stop():
    now = [10.0]
    feed = f.PilotFeed(Wingman(), lambda _: None, clock=lambda: now[0])
    feed._update(PILOT)
    assert feed.current() == PILOT
    now[0] += 2.5
    assert feed.current() == UNKNOWN
    asyncio.run(feed.close())
    feed._update(PILOT)
    assert feed.current() == UNKNOWN


@pytest.mark.parametrize("identity", (transport.FLIGHT, setup.MARKET_FLIGHT))
def test_declined_fallback_does_not_retry(monkeypatch, identity):
    calls = []
    monkeypatch.setattr(setup, "flight_module", lambda: identity)

    @asynccontextmanager
    async def declined(module):
        calls.append(module)
        raise transport.Declined("declined")
        yield

    monkeypatch.setattr(transport, "open_link", declined)
    feed = f.PilotFeed(Wingman(), lambda _: None)
    asyncio.run(feed._serve())
    assert calls == [identity]
    assert feed.current() == UNKNOWN


def test_disconnect_withdraws_fallback_status(monkeypatch):
    monkeypatch.setattr(setup, "flight_module", lambda: transport.FLIGHT)
    notices, closed = [], []
    feed = f.PilotFeed(Wingman(), notices.append)

    class Socket:
        count = 0

        async def recv(self):
            self.count += 1
            if self.count > 1:
                raise ConnectionError("synthetic disconnect")
            return frame(sentAt=__import__("time").time_ns() // 1_000_000)

    @asynccontextmanager
    async def link(module):
        try:
            yield Socket()
        finally:
            closed.append(True)

    async def stop_after_disconnect(delay):
        assert delay == 1
        feed._stop.set()

    monkeypatch.setattr(transport, "open_link", link)
    monkeypatch.setattr(f.asyncio, "sleep", stop_after_disconnect)
    asyncio.run(feed._serve())
    assert closed == [True]
    assert notices == [Notice("telemetry_unknown", "versemfd")]
    assert feed.current() == UNKNOWN


def test_native_takeover_closes_fallback(monkeypatch):
    monkeypatch.setattr(setup, "flight_module", lambda: transport.FLIGHT)
    wingman = Wingman()
    received, closed = [], []

    class Socket:
        async def recv(self):
            received.append(True)
            if len(received) == 2:
                wingman.sc_telemetry = Core()
            if len(received) > 2:
                raise transport.Declined("end synthetic link")
            return frame(seq=len(received), sentAt=__import__("time").time_ns() // 1_000_000)

    @asynccontextmanager
    async def link(module):
        try:
            yield Socket()
        finally:
            closed.append(True)

    monkeypatch.setattr(transport, "open_link", link)
    feed = f.PilotFeed(wingman, lambda _: None)
    asyncio.run(feed._serve())
    assert len(received) == 2
    assert closed == [True]
    assert feed.current() == PILOT


def test_close_cancels_owned_loop_and_releases_link(monkeypatch):
    monkeypatch.setattr(setup, "flight_module", lambda: transport.FLIGHT)
    closed = []

    async def run():
        queue = asyncio.Queue()

        class Socket:
            async def recv(self):
                return await queue.get()

        @asynccontextmanager
        async def link(module):
            assert module == transport.FLIGHT
            try:
                yield Socket()
            finally:
                closed.append(True)

        monkeypatch.setattr(transport, "open_link", link)
        feed = f.PilotFeed(Wingman(), lambda _: None)
        task = asyncio.create_task(feed._serve())
        await queue.put(frame(sentAt=__import__("time").time_ns() // 1_000_000))
        for _ in range(100):
            if feed.current() == PILOT:
                break
            await asyncio.sleep(.01)
        assert feed.current() == PILOT
        await feed.close()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert feed.current() == UNKNOWN

    asyncio.run(run())
    assert closed == [True]


def test_optional_module_permission_and_integrity(monkeypatch, tmp_path):
    manifest = json.loads((MODULE / "module.json").read_text(encoding="utf-8"))
    assert manifest["permissions"].keys() == {"link", "telemetry"}
    assert manifest["permissions"]["link"] is True
    assert all(not p.startswith("plugins.") for p in manifest["permissions"]["telemetry"])
    folder = tmp_path / "wingman-flight"
    shutil.copytree(MODULE, folder)
    monkeypatch.setattr(setup, "_modules_directory", lambda: tmp_path)
    assert setup.flight_installed()
    (folder / "main.js").write_text("changed", encoding="utf-8")
    assert not setup.flight_installed()


def test_short_landing_and_unobserved_link_gap_both_break_advice():
    now, notices = [0.], []
    feed = f.PilotFeed(Wingman(), notices.append, clock=lambda: now[0])
    feed._update(PILOT)
    feed._update(f.Status("pilot", "normal", False))
    feed._update(PILOT)
    now[0] += 2.6
    feed._update(PILOT)
    assert notices == [Notice("flight_ended", "versemfd"), Notice("telemetry_lost", "versemfd")]
