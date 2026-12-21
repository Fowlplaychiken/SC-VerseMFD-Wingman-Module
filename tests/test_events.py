"""Synthetic public facade events only."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from enum import Enum
from types import SimpleNamespace

import pytest

from wingman_navigation import transport
from wingman_navigation.events import EventAdapter, LiveSource, Notice, SIMULATOR_PAUSED, telemetry_access


class Sub:
    def __init__(self):
        self.closed = False

    def unsubscribe(self):
        self.closed = True


class Log:
    available = True
    environment = "LIVE"

    def __init__(self):
        self.callbacks = {}
        self.subs = []

    def on(self, name, callback):
        self.callbacks[name] = callback
        sub = Sub()
        self.subs.append(sub)
        return sub


class Telemetry(Log):
    released = True
    live = True

    def on_state(self, callback, interval):
        assert interval == 1.0
        self.state_callback = callback
        sub = Sub()
        self.subs.append(sub)
        return sub


def setup():
    host = SimpleNamespace(sc_gamelog=Log(), sc_telemetry=Telemetry())
    notices = []
    adapter = EventAdapter(notices.append, clock=lambda: 1000.0)
    assert adapter.start(host)
    return host, notices, adapter


def log_event(kind="mission_complete", **changes):
    fields = dict(type=kind, status="observed", time=datetime.fromtimestamp(999, timezone.utc),
                  environment="LIVE", catching_up=False, data={"mission_name": "PRIVATE"})
    return SimpleNamespace(**(fields | changes))


def state(locomotion, role="", vehicle_type=None):
    return {"player": {"locomotion": locomotion, "crew_role": role},
            "vehicle": {"type": vehicle_type} if vehicle_type else None}


def test_only_fresh_observed_completed_missions_and_arrivals():
    host, notices, adapter = setup()
    log = host.sc_gamelog
    for event in (log_event(catching_up=True), log_event(status="failed"),
                  log_event(time=None), log_event(time=970.0), log_event(time=1005.0),
                  log_event(environment="PTU"), log_event("mission_failed"),
                  log_event("mission_withdrawn"), log_event("mission_accepted")):
        adapter._on_log(adapter._generation, event)
    assert notices == []
    log.callbacks["mission_complete"](log_event())
    log.callbacks["mission_complete"](log_event())
    log.callbacks["qt_arrived"](log_event("qt_arrived"))
    log.callbacks["session_start"](log_event("session_start"))
    assert notices == [Notice("mission_complete", "game_log"), Notice("quantum_arrived", "game_log"),
                       Notice("session_start", "game_log")]


def test_pilot_entry_requires_observed_transition_and_spaceship():
    host, notices, _ = setup()
    update = host.sc_telemetry.state_callback
    update(state("seated", "pilot", "spaceship"))  # startup baseline
    update(state("seated", "pilot", "spaceship"))
    update(state("seated", "gunner", "spaceship"))
    update(state("seated", "crew", "spaceship"))
    update(state("seated", "pilot", "ground"))
    update(state("on_foot"))
    update(state("seated", "pilot", "spaceship"))
    update(state("seated", "pilot", "spaceship"))
    assert notices == [Notice("pilot_left", "telemetry_state"), Notice("pilot_entered", "telemetry_state")]


def test_unknown_and_lost_state_invalidate_without_inventing_entry():
    host, notices, _ = setup()
    update = host.sc_telemetry.state_callback
    update(state("seated", "pilot", "spaceship"))
    update(state("seated", "pilot"))  # vehicle frame missing
    update(state("seated", "pilot", "spaceship"))
    update(None)
    update(None)
    update(state("seated", "pilot", "spaceship"))
    assert notices == [Notice("telemetry_unknown", "telemetry_state"), Notice("telemetry_lost", "telemetry_state")]


def test_disabled_reader_ignores_late_live_callbacks():
    host, notices, _ = setup()
    reader = host.sc_telemetry
    reader.available = False
    reader.callbacks["jump_started"](SimpleNamespace(type="jump_started", time=999.0))
    reader.state_callback(state("on_foot"))
    reader.state_callback(state("seated", "pilot", "spaceship"))
    assert not notices


def test_derived_events_require_live_fresh_stream_and_dedupe():
    host, notices, _ = setup()
    t = host.sc_telemetry
    t.callbacks["jump_started"](SimpleNamespace(type="jump_started", time=999.0))
    t.callbacks["jump_started"](SimpleNamespace(type="jump_started", time=999.0))
    t.callbacks["jump_finished"](SimpleNamespace(type="jump_finished", time=1000.0))
    t.callbacks["respawned"](SimpleNamespace(type="respawned", time=1000.0))
    t.live = False
    t.callbacks["jump_started"](SimpleNamespace(type="jump_started", time=1000.0))
    assert notices == [Notice("jump_started", "telemetry_derived"), Notice("jump_ended", "telemetry_derived"),
                       Notice("respawned", "telemetry_derived")]


def test_stop_and_restart_ignore_old_callbacks_and_unreleased_telemetry():
    host, notices, adapter = setup()
    old = host.sc_gamelog.callbacks["mission_complete"]
    assert adapter.stop()
    assert all(s.closed for s in host.sc_gamelog.subs + host.sc_telemetry.subs)
    host.sc_telemetry.released = False
    assert adapter.start(host)
    old(log_event())
    assert notices == []
    host.sc_gamelog.callbacks["mission_complete"](log_event())
    assert notices == [Notice("mission_complete", "game_log")]
    assert adapter.stop()


def test_failed_registration_detaches_partial_subscriptions():
    log = Log()
    def fail(name, callback):
        if name == "qt_arrived":
            raise RuntimeError("PRIVATE")
        return Log.on(log, name, callback)
    log.on = fail
    host = SimpleNamespace(sc_gamelog=log, sc_telemetry=SimpleNamespace(released=False))
    adapter = EventAdapter(lambda _: None)
    assert not adapter.start(host)
    assert all(s.closed for s in log.subs)
    assert adapter.stop()


def test_no_available_source():
    adapter = EventAdapter(lambda _: None)
    assert not adapter.start(SimpleNamespace())
    assert adapter.stop()


def test_landing_between_guidance_samples_ends_the_flight_once():
    host, notices, _ = setup()
    update = host.sc_telemetry.state_callback
    for landed in (True, False, False, True, True, False):
        sample = state("seated", "pilot", "spaceship")
        sample["vehicle"]["landed"] = landed
        update(sample)
    assert notices == [Notice("flight_ended", "telemetry_state")]


def test_public_reader_status_distinguishes_off_waiting_and_legacy():
    class State(str, Enum):
        OFF = "off"
        WAITING = "waiting"

    reader = SimpleNamespace(released=True, available=True, answering=False, live=True,
                             status=SimpleNamespace(state=State.OFF))
    host = SimpleNamespace(sc_telemetry=reader, sc_gamelog=Log())
    assert not telemetry_access(host).allowed
    reader.live = False
    reader.status.state = State.WAITING
    assert telemetry_access(host).native is reader
    reader.released = False
    assert telemetry_access(host).legacy
    host.sc_gamelog.environment = "SIMULATOR"
    assert telemetry_access(host).blocked == SIMULATOR_PAUSED
    assert not telemetry_access(host).legacy


def test_cockpit_requires_a_readable_source_even_before_the_first_real_log_event():
    reader = SimpleNamespace(released=True, available=True, answering=True, live=True,
                             situation=lambda: None)
    host = SimpleNamespace(sc_telemetry=reader)
    assert not telemetry_access(host).allowed
    host.sc_gamelog = SimpleNamespace(environment=False)
    assert not telemetry_access(host).allowed
    host.sc_gamelog.environment = None
    assert telemetry_access(host).native is reader


def test_running_callbacks_ignore_simulation_and_rebaseline_after_handoff():
    class PreviewTelemetry(Telemetry):
        answering = True

        @property
        def status(self):
            raise AssertionError("A live callback must not read the full status")

    now = [0.]
    source = LiveSource(clock=lambda: now[0])
    host = SimpleNamespace(sc_gamelog=Log(), sc_telemetry=PreviewTelemetry())
    notices = []
    adapter = EventAdapter(notices.append, clock=lambda: 1000, source=source)
    assert adapter.start(host)
    log, reader = host.sc_gamelog, host.sc_telemetry
    update, log_mission = reader.state_callback, log.callbacks["mission_complete"]
    jump = reader.callbacks["jump_started"]
    jump_event = SimpleNamespace(type="jump_started", time=999.0)
    on_foot, pilot = state("on_foot"), state("seated", "pilot", "spaceship")
    update(on_foot)
    update(pilot)
    assert notices == [Notice("pilot_entered", "telemetry_state")]
    log.environment = "SIMULATOR"
    update(on_foot)
    update(pilot)
    jump(jump_event)
    log_mission(log_event(environment="SIMULATOR"))
    log_mission(log_event())  # queued real log event delivered during simulation
    log.environment = "LIVE"
    log_mission(log_event(environment="SIMULATOR"))  # opens the handoff hold, never a notice
    update(on_foot)
    update(pilot)
    jump(jump_event)
    assert notices == [Notice("pilot_entered", "telemetry_state"),
                       Notice("telemetry_lost", "telemetry_state")]
    now[0] += 8
    update(pilot)  # no synthesized entry from data on the other side of the switch
    log_mission(log_event(environment="SIMULATOR"))
    log_mission(log_event())
    jump(jump_event)
    assert notices[-2:] == [Notice("mission_complete", "game_log"), Notice("jump_started", "telemetry_derived")]
    assert len(notices) == 4
    reader.answering = False  # says live, but settings say OFF
    jump(jump_event)
    update(on_foot)
    assert notices[-1] == Notice("telemetry_lost", "telemetry_state")
    reader.answering = True
    update(pilot)
    assert len(notices) == 5
    assert adapter.stop()


def test_bridge_does_not_open_during_simulation_or_use_a_reply_after_takeover(monkeypatch):
    now = [0.]
    source = LiveSource(clock=lambda: now[0])
    log = Log()
    host = SimpleNamespace(sc_gamelog=log, sc_telemetry=SimpleNamespace(
        released=True, available=True, answering=False, live=True,
        status=SimpleNamespace(state="off")))
    calls = []

    @asynccontextmanager
    async def link():
        calls.append("open")
        yield object()

    async def exchange(_, operation, **options):
        calls.append(operation)
        if operation == "nav.display":
            log.environment = "SIMULATOR"
            return "sent"
        return {"link.connected": True, "telemetry.live": False}

    monkeypatch.setattr(transport, "open_link", link)
    monkeypatch.setattr(transport, "_exchange", exchange)

    async def exercise():
        log.environment = "SIMULATOR"
        with pytest.raises(transport.NotReady, match="cockpit simulator"):
            await transport.request(wingman=host, source=source)
        assert calls == []
        log.environment = "LIVE"
        with pytest.raises(transport.NotReady, match="handing back"):
            await transport.request(wingman=host, source=source)
        now[0] += 8
        with pytest.raises(transport.NotReady, match="telemetry"):
            await transport.request(wingman=host, source=source)
        assert calls == []
        host.sc_telemetry.live = False
        host.sc_telemetry.status.state = "waiting"
        assert (await transport.request(wingman=host, source=source))["telemetry.live"] is False
        assert await transport.request(transport.Display("route", True), wingman=host,
                                       source=source) == "uncertain"
        assert calls == ["open", "nav.read", "open", "nav.display"]

    asyncio.run(exercise())


def test_adapter_started_during_simulation_holds_even_without_a_simulated_callback():
    now = [0.]
    source = LiveSource(clock=lambda: now[0])
    log, reader = Log(), Telemetry()
    log.environment = "SIMULATOR"
    notices = []
    adapter = EventAdapter(notices.append, clock=lambda: 1000, source=source)
    assert adapter.start(SimpleNamespace(sc_gamelog=log, sc_telemetry=reader))
    log.environment = "LIVE"
    log.callbacks["mission_complete"](log_event())
    assert notices == []
    now[0] += 8
    log.callbacks["mission_complete"](log_event())
    assert notices == [Notice("mission_complete", "game_log")]
    assert adapter.stop()
