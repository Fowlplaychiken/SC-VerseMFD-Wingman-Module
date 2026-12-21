"""Synthetic public facade events only."""

from datetime import datetime, timezone
from types import SimpleNamespace

from wingman_navigation.events import EventAdapter, Notice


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
