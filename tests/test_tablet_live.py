"""A slow tool must not block a Wilma cue or create any effects on its own."""
import asyncio
import json
import time
from types import SimpleNamespace

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from wingman_navigation import tablet, tablet_live


class Source:
    def __init__(self):
        self.warnings = None
        self.calls = []
        self.waiting = False
        self.radio = {"v": 1, "state": "paused", "volume": 38, "muted": True, "station": "The Base"}
        self.owners = {"sc_radio_control": "ScRadio", "wilma_status": "WailingWilma",
                       "get_timer_status": "EnhancedTimers", "radio_status": "RadioChatter"}

    def source(self, name):
        return self.owners.get(name)

    async def invoke(self, name, args):
        raise AssertionError("A passive refresh must never call a Wingman tool")

    async def timer_snapshot(self):
        self.calls.append("timers")
        if self.waiting:
            await asyncio.sleep(100)
        return json.dumps({"v": 1, "count": 1, "remaining_s": 71, "what": "private itinerary"})

    async def warning_snapshot(self):
        self.calls.append("wilma")
        return json.dumps({"v": 1, "state": "watching", "muted": True, "warning": self.warnings,
                           "private": "ignored"})

    async def radio_snapshot(self):
        self.calls.append("radio")
        return json.dumps(self.radio)


def pilot(source):
    host = SimpleNamespace(name="Test pilot", tools=source,
                           skills=SimpleNamespace(has=lambda name: name in source.owners.values()))
    source.detach = [tablet_live.panel_link.attach(host, name, fn) for name, fn in (
        ("radio", source.radio_snapshot), ("wilma", source.warning_snapshot),
        ("timers", source.timer_snapshot))]
    return host


def test_status_buttons_read_the_live_snapshot_instead_of_parsing_a_spoken_reply():
    async def run():
        source = Source()
        host = pilot(source)
        try:
            assert await tablet_live.status_reply(host, "wilma_status") == "Wilma: watching"
            assert await tablet_live.status_reply(host, "timers_status") == "Timers: 1  Next 00:01:11"
            assert await tablet_live.status_reply(host, "status") == "Radio: paused"
            for action in ("wilma_mute", "station_next", "play_default", "chatter_status"):
                assert await tablet_live.status_reply(host, action) is None
            assert source.calls == ["wilma", "timers", "radio"]
            source.owners.clear()
            assert await tablet_live.status_reply(host, "wilma_status") is None
        finally:
            for detach in source.detach:
                detach()
    asyncio.run(run())


def test_live_link_without_taps_is_scoped_fresh_and_cancellable():
    async def run():
        source = Source()
        source.waiting = True
        finished = asyncio.Event()

        async def listen(ws):
            try:
                await tablet._receive(ws, pilot(source), "", allow_tuner=True)
            finally:
                finished.set()

        async with serve(listen, "127.0.0.1", 0) as server:
            host, port = server.sockets[0].getsockname()
            async with connect(f"ws://{host}:{port}") as client:
                async def get(source):
                    async with asyncio.timeout(2):
                        while True:
                            frame = json.loads(await client.recv())
                            assert frame["t"] == "controls.live" and frame["session"] == session
                            assert 0 <= time.time() * 1000 - frame["at"] <= 1500
                            assert "private" not in str(frame)
                            if frame["source"] == source:
                                return frame
                hello = json.loads(await client.recv())
                session = hello["session"]
                first = await get("wilma")
                assert first["value"] == {"state": "watching", "muted": True, "warning": None}
                source.warnings = {"key": "smoke", "rank": 2, "ttl_ms": 450, "text": "private"}
                cue = await get("wilma")
                assert cue["value"]["warning"] == {"key": "smoke", "rank": 2, "ttl_ms": 450}
                source.warnings = None
                clear = await get("wilma")
                assert clear["value"]["warning"] is None
                assert first["seq"] < cue["seq"] < clear["seq"]
                assert set(source.calls) == {"wilma", "radio", "timers"}
            await asyncio.wait_for(finished.wait(), 0.5)
            n = len(source.calls)
            await asyncio.sleep(0.02)
            assert len(source.calls) == n
            for detach in source.detach:
                detach()
    asyncio.run(run())


def test_redaction_and_typed_values():
    assert tablet_live._wilma('{"v":1,"state":"standby","muted":false,"warning":null}') == {
        "state": "standby", "muted": False, "warning": None}
    source = Source()
    host = pilot(source)
    source.radio["station"] = "https://private.invalid/data"
    source.radio["volume"] = True
    assert asyncio.run(tablet_live.read(host, "radio")) == {
        "state": "paused", "station": None, "volume": None, "muted": True}
    assert asyncio.run(tablet_live.read(host, "timers")) == "Timers: 1  Next 00:01:11"
    for key, rank, ttl in (("named by user", 2, 100), ("hull", True, 500), ("hull", 1, 2100)):
        source.warnings = {"key": key, "rank": rank, "ttl_ms": ttl}
        assert asyncio.run(tablet_live.read(host, "wilma"))["warning"] is None
    assert tablet_live._wilma(json.dumps({"v": 1, "state": "stopped", "muted": False,
        "warning": {"key": "fire", "rank": 1, "ttl_ms": 500}}))["warning"] is None
    for detach in source.detach:
        detach()


def test_overlapping_pilots_and_inflight_detach_are_quiet():
    async def exercise():
        one = Source()
        host = pilot(one)
        other = SimpleNamespace(name="Other", tools=one, skills=host.skills)
        assert await tablet_live.read(other, "radio") is None
        two = Source()
        duplicate = pilot(two)
        assert await tablet_live.read(host, "radio") is None
        assert await tablet_live.read(duplicate, "radio") is None
        for detach in two.detach:
            detach()
        assert (await tablet_live.read(host, "radio"))["station"] == "The Base"
        one.owners["wilma_status"] = "WrongOwner"
        assert await tablet_live.read(host, "wilma") is None
        for detach in one.detach:
            detach()
        assert await tablet_live.read(host, "radio") is None

        class Delayed:
            async def snapshot(self):
                await asyncio.sleep(0)
                return "old session"

        late = Delayed()
        detach = tablet_live.panel_link.attach(host, "radio", late.snapshot)
        read = asyncio.create_task(tablet_live.panel_link.sample(host, "radio"))
        await asyncio.sleep(0)
        detach()
        assert await read is None

    asyncio.run(exercise())

def test_song_is_optional_filtered_and_absent_on_older_controls():
    def encode(song="Horizons — Breakaway", state="playing"):
        return json.dumps({"v": 1, "station": "Horizon 99.5", "state": state,
                           "volume": 60, "muted": False, "song": song})
    assert "song" not in tablet_live._radio(encode())
    current = tablet_live._radio(encode(), console=True)
    assert current["station"] == "Horizon 99.5" and current["song"] == "Horizons — Breakaway"
    for title in ("https://private.test/song", "secret.mp3", "C:\\Music", "a@b.test", "{plugins.name}",
                  "wrong\nline", "abc\u202e", "a" * 140, ["not text"]):
        assert "song" not in tablet_live._radio(encode(title), console=True)
    assert "song" not in tablet_live._radio(encode(state="idle"), console=True)
    assert "song" not in tablet_live._radio(encode(state="unknown"), console=True)
