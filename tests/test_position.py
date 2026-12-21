"""Lifecycle and end-to-end callback checks with synthetic game events."""
import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import time

import pytest

from test_events import Log, Telemetry, log_event, state
from test_navigation import LIVE, NOW
from wingman_navigation import position, transport
from wingman_navigation.events import Notice


@pytest.mark.parametrize("patch,expected", [
    ({}, "recent"),
    ({"link.connected": False}, "offline"),
    ({"telemetry.live": False}, "waiting"),
    ({"route.stale": True}, "needed"),
    ({"spot.track_lost": True}, "needed"),
    ({"spot.fix_time_ms": True}, "needed"),
    ({"spot.fix_time_ms": NOW}, "needed"),
    ({"route.fix.uncertainty_m": 501}, "needed"),
    ({"guide.estimated": True, "guide.drift_m": 499}, "tracking"),
    ({"guide.estimated": True, "guide.drift_m": 501}, "needed"),
    ({"guide.estimated": True, "guide.drift_m": float("nan")}, "needed"),
    ({"route.active": False, "spot.source": "estimate"}, "needed"),
])
def test_quality_requires_current_consistent_evidence(patch, expected):
    assert position.quality({**LIVE, **patch}, NOW) == expected


def test_events_run_one_read_and_no_keys_or_tool(monkeypatch):
    now = [100.]
    hud = NS(info_enabled=True, add_info=AsyncMock(return_value=True))
    log, telemetry = Log(), Telemetry()
    host = NS(sc_gamelog=log, sc_telemetry=telemetry, hud=hud)
    checks = position.PositionChecks(host, delay=0, clock=lambda: now[0])
    request = AsyncMock(return_value={**LIVE, "spot.stale": True})
    monkeypatch.setattr(transport, "request", request)
    monkeypatch.setattr(position, "_now_ms", lambda: NOW)

    async def exercise():
        checks.configure(True)
        mission = log.callbacks["mission_complete"]
        update = telemetry.state_callback
        update(state("on_foot"))
        update(state("seated", "gunner", "spaceship"))
        mission(log_event(time=time.time(), catching_up=True))
        assert checks._task is None
        event = log_event(time=time.time())
        mission(event)
        mission(event)
        update(state("seated", "pilot", "spaceship"))
        await checks._task
        request.assert_awaited_once_with(wingman=host, background=True, source=checks.source)
        hud.add_info.assert_awaited_once()
        assert "/showlocation" in hud.add_info.await_args.args[1]
        assert "PRIVATE" not in repr(hud.add_info.await_args)
        update(state("on_foot"))
        now[0] += 30
        update(state("seated", "pilot", "spaceship"))
        await checks._task
        assert request.await_count == 2 and hud.add_info.await_count == 1
        now[0] += 90
        # Only a fix at or after leaving the old seat can resume guidance.
        assert checks.current(LIVE)["route.stale"] is True
        request.return_value = {**LIVE, "spot.fix_time_ms": NOW, "route.fix.time_ms": NOW}
        mission(log_event(time=event.time + .25))
        await checks._task
        assert request.await_count == 3 and hud.add_info.await_count == 1
        checks.close()
        assert all(s.closed for s in (*log.subs, *telemetry.subs))
        mission(log_event(time=time.time()))
        assert checks._task is None
    asyncio.run(exercise())


def test_jump_cancels_obsolete_read_and_fresh_fix_reopens_navigation(monkeypatch):
    hud = NS(info_enabled=True, add_info=AsyncMock())
    checks = position.PositionChecks(NS(hud=hud), delay=0)
    now = [NOW]
    monkeypatch.setattr(position, "_now_ms", lambda: now[0])

    async def exercise():
        started = asyncio.Event()
        async def pending(**kwargs):
            started.set()
            await asyncio.Event().wait()
        monkeypatch.setattr(transport, "request", pending)
        checks.configure(True)
        checks.notice(Notice("mission_complete", "game_log"))
        task = checks._task
        await started.wait()
        checks.notice(Notice("jump_started", "telemetry_derived"))
        with pytest.raises(asyncio.CancelledError):
            await task
        assert checks.current(LIVE)["route.stale"] is True
        assert LIVE["route.stale"] is False
        hud.add_info.assert_not_awaited()
        now[0] += 100
        fresh = {**LIVE, "route.fix.time_ms": NOW + 1, "spot.fix_time_ms": NOW + 1}
        assert checks.current(fresh) == fresh
        checks.close()
    asyncio.run(exercise())


def test_declined_link_stays_quiet_and_no_events_work_when_disabled(monkeypatch):
    request = AsyncMock(side_effect=transport.Declined("Declined"))
    monkeypatch.setattr(transport, "request", request)
    checks = position.PositionChecks(NS(), delay=0)

    async def exercise():
        checks.configure(False)
        event = Notice("quantum_arrived", "game_log")
        checks.notice(event)
        assert checks._task is None
        checks.configure(True)
        checks.notice(event)
        await checks._task
        checks.notice(event)
        await asyncio.sleep(0)
        request.assert_awaited_once()
        checks.close()
    asyncio.run(exercise())


def test_quiet_director_still_invalidates_old_course_without_gps_reads(monkeypatch):
    hud = NS(info_enabled=True, add_info=AsyncMock())
    log, telemetry, breaks = Log(), Telemetry(), []
    checks = position.PositionChecks(NS(hud=hud, sc_gamelog=log, sc_telemetry=telemetry),
                                     delay=0, on_break=lambda: breaks.append(True))
    request = AsyncMock()
    monkeypatch.setattr(transport, "request", request)
    monkeypatch.setattr(position, "_now_ms", lambda: NOW)

    async def exercise():
        checks.configure(True, reminders=False)
        update = telemetry.state_callback
        update(state("seated", "pilot", "spaceship"))
        log.callbacks["mission_complete"](log_event(time=time.time()))
        assert not breaks
        log.callbacks["qt_arrived"](log_event("qt_arrived", time=time.time()))
        update(state("seated", "gunner", "spaceship"))
        update(state("seated", "pilot", "spaceship"))
        assert len(breaks) == 3
        assert checks.current(LIVE)["route.stale"]
        assert checks._task is None
        request.assert_not_awaited()
        hud.add_info.assert_not_awaited()
        checks.close()
        update(None)
        assert len(breaks) == 3
    asyncio.run(exercise())
