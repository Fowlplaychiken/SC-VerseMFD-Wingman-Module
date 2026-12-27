"""Run the voice path and supplier callbacks on a controlled clock, without game input."""

import asyncio
from runpy import run_module
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from test_direct import Commands
from test_events import Log, Telemetry
from test_flight import Core
from test_main import HostSkill
from test_navigation import LIVE, NOW
from wingman_navigation import flight, local_voice, orders, position, transport
from wingman_navigation.events import Notice


class Cockpit:
    def __init__(self, monkeypatch):
        self.now = 100
        host = NS(Skill=HostSkill, tool=lambda **kw: lambda fn: fn)
        monkeypatch.setitem(sys.modules, "skills.skill_base", host)
        main = NS(**run_module("wingman_navigation.main"))
        self.hud = NS(info_enabled=True, add_info=AsyncMock(return_value=True))
        self.core = Telemetry()
        self.state = Core().data
        self.core.state = lambda: self.state
        self.host = NS(name="Scout", sc_telemetry=self.core, sc_gamelog=Log(), hud=self.hud,
                       commands=Commands(), skills=NS(has=Mock(return_value=False)),
                       tools=NS(invoke=AsyncMock(), source=Mock(return_value="ScPosition")))
        self.skill = main.WingmanNavigation(None, None, self.host)
        self.options = dict(use_instant_navigation=True, gps_interval="30", position_checks=False)
        self.skill.retrieve_custom_property_value = lambda key, _: self.options.get(key)
        self.checks = self.skill._checks
        self.checks._clock = lambda: self.now
        self.checks._delay = 0
        monkeypatch.setattr(position, "_now_ms", lambda: NOW + (self.now - 100) * 1000)
        self.link = AsyncMock(return_value=LIVE)
        monkeypatch.setattr(transport, "request", self.link)

    async def open(self):
        await self.skill._configure_checks()
        self.core.state_callback(self.state)

    async def say(self, message):
        await self.skill.on_add_user_message(message)
        (cmd,) = self.host.commands.all()
        params = cmd.actions[0].skill_action.parameters
        answer = await cmd.func(**params)
        assert await cmd.func(**params) == "."
        assert not self.host.commands.all()
        return answer

    async def start(self):
        assert "confirm auto GPS" in await self.say("Scout, start auto GPS.")
        assert "Auto GPS on" in await self.say("Confirm auto G P S")

    async def advance(self, seconds):
        for _ in range(seconds):
            self.now += 1
            self.core.state_callback(self.state)
            task = self.checks._task
            if task and not task.done():
                await task


@pytest.fixture
def cockpit(monkeypatch):
    c = Cockpit(monkeypatch)
    yield c
    c.checks.close()
    c.host.tools.invoke.assert_not_awaited()
    for call in c.link.await_args_list:
        assert not call.args and "action" not in call.kwargs


@pytest.mark.parametrize("interval", [15, 30, 60])
def test_tick_once_per_interval_only_after_one_confirmation(cockpit, interval):
    c = cockpit
    c.options["gps_interval"] = str(interval)

    async def fly():
        await c.open()
        await c.advance(70)
        assert "No matching" in await c.say("Confirm auto GPS")
        assert "confirm auto GPS" in await c.say("Enable automatic GPS")
        c.link.assert_not_awaited()
        assert "Auto GPS on" in await c.say("Confirm auto GPS")
        assert "No matching" in await c.say("Confirm auto GPS")
        await c.advance(interval - 1)
        assert c.link.await_count == 1
        c.link.return_value = {**LIVE, "guide.estimated": True, "guide.drift_m": 100}
        await c.advance(1)
        assert "estimated" in (await c.say("Auto GPS status")).lower()
        assert str(interval) in await c.say("Is auto GPS on?")
        await c.advance(interval)
        assert c.link.await_count == 3
        assert c.hud.add_info.await_count == 1
        assert "off" in await c.say("Stop automatic GPS")
        await c.advance(interval + 1)
        assert c.link.await_count == 3

    asyncio.run(fly())


@pytest.mark.parametrize("phrase", ["Don't start auto GPS", "Stop auto GPS and turn it on",
                                    "If I leave, start auto GPS", "Yes", "Start GPS", "Confirm"])
def test_no_implied_order(phrase):
    assert orders.parse(phrase) is None


def test_disabled_interrupted_expired_and_changed_seat_confirmations(cockpit):
    c = cockpit

    async def fly():
        c.options["gps_interval"] = "off"
        await c.skill._configure_checks()
        assert "interval" in await c.say("Start auto GPS")
        assert "No matching" in await c.say("Confirm auto GPS")
        c.options["gps_interval"] = "30"
        await c.open()
        await c.say("Start GPS checks")
        await c.say("GPS checks status")
        assert "No matching" in await c.say("Confirm auto GPS")
        await c.say("Start auto GPS")
        item, when = c.skill._orders.pending
        c.skill._orders.pending = item, when - 46
        assert "No matching" in await c.say("Confirm auto GPS")
        await c.say("Start auto GPS")
        c.core.state_callback({"player": {"locomotion": "on_foot"}})
        assert "pilot seat" in await c.say("Confirm auto GPS")
        assert "pilot seat" in await c.say("Start auto GPS")
        c.core.state_callback(c.state)
        await c.say("Start auto GPS")
        c.core.state_callback({"player": {"locomotion": "on_foot"}})
        c.core.state_callback(c.state)
        assert "again" in await c.say("Confirm auto GPS")
        c.link.assert_not_awaited()

    asyncio.run(fly())


@pytest.mark.parametrize("event", ["pilot_left", "telemetry_unknown", "telemetry_lost",
                                   "session_start", "respawned", "pilot_entered"])
def test_session_does_not_restart_after_seat_or_source_changes(cockpit, event):
    async def fly(c):
        await c.open()
        await c.start()
        c.checks.notice(Notice(event, "telemetry_state"))
        await c.advance(65)
        assert "off" in await c.say("Auto GPS status")
        c.link.assert_awaited_once()
    asyncio.run(fly(cockpit))


def test_jumps_pause_landing_does_not_end_and_lost_heartbeat_never_resumes(cockpit):
    async def fly(c):
        await c.open()
        await c.start()
        c.state["vehicle"]["landed"] = True
        await c.advance(1)
        assert "every" in await c.say("Auto GPS status")
        c.state["derived"]["in_jump"] = True
        await c.advance(32)
        assert "pause" in await c.say("Auto GPS status")
        c.link.assert_awaited_once()
        c.state["derived"]["in_jump"] = False
        await c.advance(1)
        assert "Fix needed" in await c.say("Auto GPS status")
        assert c.link.await_count == 2
        c.now += 5
        await c.advance(60)
        assert "off" in await c.say("Auto GPS status")
        assert c.link.await_count == 2
    asyncio.run(fly(cockpit))


def test_seat_change_mid_confirmation_cannot_arm_on_return(cockpit):
    async def fly(c):
        await c.open()
        await c.say("Start auto GPS")
        async def leave(**kwargs):
            c.core.state_callback(None)
            c.core.state_callback(c.state)
            return LIVE
        c.link.side_effect = leave
        assert "off" in await c.say("Confirm auto GPS")
        await c.advance(35)
        c.link.assert_awaited_once()
    asyncio.run(fly(cockpit))


def test_stop_during_check_and_repeated_source_changes(cockpit):
    async def fly(c):
        await c.open()
        await c.start()
        entered = asyncio.Event()
        async def pending(**kwargs):
            entered.set()
            await asyncio.Event().wait()
        c.link.side_effect = pending
        await c.advance(29)
        c.now += 1
        c.core.state_callback(c.state)
        task = c.checks._task
        await entered.wait()
        assert "off" in await c.say("Turn off auto GPS")
        with pytest.raises(asyncio.CancelledError):
            await task
        await c.advance(30)
        assert c.link.await_count == 2
        c.hud.add_info.assert_not_awaited()
    asyncio.run(fly(cockpit))


def test_legacy_heartbeat_same_state_and_seat_loss(cockpit):
    async def fly(c):
        c.core.released = False
        c.checks.configure(True, reminders=False, interval=15)
        feed = flight.PilotFeed(c.host, c.checks.notice, clock=lambda: c.now, sample=c.checks.sample)
        seat = flight.Status("pilot", "normal", True)
        feed._update(seat)
        await c.start()
        for _ in range(15):
            c.now += 1
            feed._update(seat)
        await c.checks._task
        assert c.link.await_count == 2
        feed._update(flight.Status("other", "normal", False))
        feed._update(seat)
        assert "off" in await c.say("Auto GPS status")
        await feed.close()
    asyncio.run(fly(cockpit))


@pytest.mark.parametrize("shortcut", [False, True])
def test_update_receipt_requires_a_new_valid_fix_without_access_to_chat(cockpit, shortcut):
    async def fly(c):
        c.options["position_checks"] = True
        await c.open()
        c.host.skills.has.return_value = True
        c.link.return_value = {**LIVE, "spot.track_lost": True}
        if shortcut:
            action = NS(skill_name="ScPosition", function_name="read_position")
            mine = NS(actions=[NS(skill_action=action)], instant_activation=["Refresh my GPS"], name="Position")
            c.host.commands.commands.append(mine)
            await c.skill.on_add_user_message("Refresh my GPS")
            assert c.host.commands.all() == (mine,)
            assert await c.skill.get_prompt() is None
            c.link.assert_not_awaited()
        else:
            assert "45 seconds" in await c.say("Refresh my GPS")
        c.link.return_value = LIVE
        await c.advance(2)
        c.hud.add_info.assert_not_awaited()
        c.link.return_value = {**LIVE, "spot.fix_time_ms": NOW + 1000}
        await c.advance(3)
        c.hud.add_info.assert_not_awaited()
        c.link.return_value["route.fix.time_ms"] = NOW + 1000
        await c.advance(3)
        c.hud.add_info.assert_awaited_once()
        assert "new position fix" in c.hud.add_info.await_args.args[1]
        calls = c.link.await_count
        await c.advance(46)
        assert c.link.await_count == calls
    asyncio.run(fly(cockpit))


def test_link_loss_busy_and_decline_cannot_keep_a_good_reading(cockpit):
    async def fly(c):
        await c.open()
        await c.start()
        c.link.side_effect = transport.NotReady("private link error")
        await c.advance(30)
        result = await c.say("Auto GPS status")
        assert "link unavailable" in result and "private" not in result
        c.link.side_effect = None
        c.link.return_value = {**LIVE, "link.connected": False}
        await c.advance(30)
        assert "connection" in await c.say("Auto GPS status")
        c.link.side_effect = transport.Declined("private refusal")
        await c.advance(30)
        assert "off" in await c.say("Auto GPS status")
        await c.advance(60)
        assert c.link.await_count == 4
        assert "private" not in repr(c.hud.add_info.await_args_list)
    asyncio.run(fly(cockpit))


@pytest.mark.parametrize("change", ["simulator", "seat", "injury", "off", "telemetry", "close"])
def test_automatic_shutdown_does_not_silently_rearm(cockpit, change):
    async def fly(c):
        await c.open()
        await c.start()
        if change == "simulator":
            c.host.sc_gamelog.environment = "SIMULATOR"
        elif change == "seat":
            c.state["player"]["crew_role"] = "gunner"
        elif change == "injury":
            c.state["derived"]["player_down"] = True
        elif change == "telemetry":
            c.core.live = False
        elif change == "off":
            c.options["gps_interval"] = "off"
            await c.skill._configure_checks()
        else:
            c.checks.close()
        await c.advance(1)
        c.state = Core().data
        c.host.sc_gamelog.environment = "LIVE"
        c.core.live = True
        await c.advance(65)
        assert "off" in await c.say("Auto GPS status")
        c.link.assert_awaited_once()
    asyncio.run(fly(cockpit))


@pytest.mark.parametrize("fresh", [True, False])
def test_local_voice_reports_new_fix_or_timeout_without_repeating_the_command(cockpit, fresh):
    async def fly(c):
        c.hud.info_enabled = False
        c.options["position_checks"] = True
        c.host.conversation = NS(user_busy=False)
        c.host.audio = NS(output_device=None)
        replies = []
        async def say(text, *, current, output):
            assert current() and local_voice._clip_plan(text)
            replies.append(text)
            return True
        c.skill._voice = NS(speak=say, active=False)
        await c.open()
        c.link.return_value = {**LIVE, "route.stale": True}
        assert "45 seconds" in await c.say("Refresh my GPS")
        if fresh:
            c.link.return_value = {**LIVE, "spot.fix_time_ms": NOW + 500, "route.fix.time_ms": NOW + 500}
        await c.advance(45)
        assert replies == [position._RECEIVED if fresh else position._UNCONFIRMED]
        count = c.link.await_count
        await c.advance(60)
        assert c.link.await_count == count
        c.hud.add_info.assert_not_awaited()
    asyncio.run(fly(cockpit))


def test_completed_mission_coalesces_and_reuses_live_tracking_without_extra_prompts(cockpit):
    async def fly(c):
        await c.open()
        await c.start()
        await c.advance(5)
        c.link.return_value = {**LIVE, "route.stale": True}
        for _ in range(3):
            c.checks.notice(Notice("mission_complete", "game_log"))
        await c.checks._task
        assert c.link.await_count == 2
        assert "Fix needed" in await c.say("Auto GPS status")
        await c.advance(30)
        assert c.hud.add_info.await_count == 1
        c.link.return_value = {**LIVE, "guide.estimated": True, "guide.drift_m": 200}
        await c.advance(30)
        assert "estimated" in (await c.say("Auto GPS status")).lower()
        assert c.hud.add_info.await_count == 2
    asyncio.run(fly(cockpit))


def test_wrong_position_owner_cannot_claim_a_player_phrase(cockpit):
    async def fly(c):
        c.host.skills.has.return_value = True
        c.host.tools.source.return_value = "Unrelated"
        await c.open()
        await c.skill.on_add_user_message("Check my Star Citizen position")
        await c.advance(46)
        c.link.assert_not_awaited()
        c.link.return_value = {**LIVE, "spot.fix_time_ms": NOW, "route.fix.time_ms": NOW}
        assert await c.say("Refresh my GPS") == "VerseGuide has a recent fix."
        c.link.assert_awaited_once()
    asyncio.run(fly(cockpit))


def test_cached_future_timestamp_does_not_become_a_receipt_when_clock_catches_up(cockpit):
    async def fly(c):
        c.options["position_checks"] = True
        await c.open()
        c.link.return_value = {**LIVE, "spot.fix_time_ms": NOW + 1000, "route.fix.time_ms": NOW + 1000}
        assert "45 seconds" in await c.say("Refresh my GPS")
        await c.advance(45)
        c.hud.add_info.assert_awaited_once_with("VerseGuide GPS", position._UNCONFIRMED, duration=8)
    asyncio.run(fly(cockpit))


def test_refresh_cannot_cross_into_the_next_seat(cockpit):
    async def fly(c):
        c.options["position_checks"] = True
        await c.open()
        async def change(**_):
            c.core.state_callback({"player": {"locomotion": "on_foot"}})
            c.core.state_callback(c.state)
            return {**LIVE, "spot.stale": True}
        c.link.side_effect = change
        assert "changed" in await c.say("Refresh my GPS")
        assert not c.checks._after
    asyncio.run(fly(cockpit))
