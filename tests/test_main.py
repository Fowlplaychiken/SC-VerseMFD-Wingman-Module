"""Exercise the skill entry points without an installed host or paired device."""

import asyncio
from runpy import run_module
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

from test_direct import Commands


class HostSkill:
    def __init__(self, *, config, settings, wingman):
        self.wingman = wingman

    def retrieve_custom_property_value(self, name, errors):
        return name == "use_instant_navigation"


def test_navigation_listing_opens_the_fixed_public_detail_route(monkeypatch):
    host = SimpleNamespace(Skill=HostSkill, tool=lambda **options: lambda method: method)
    monkeypatch.setitem(sys.modules, "skills.skill_base", host)
    main = SimpleNamespace(**run_module("wingman_navigation.main"))
    opened = []
    monkeypatch.setitem(main._open_page.__globals__, "os",
                        SimpleNamespace(name="nt", startfile=opened.append))

    assert main._open_page("navigation_listing") == (
        "Wingman Navigation listing opened. Review it and choose whether to install and allow it."
    )
    assert opened == ["https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km"]
    assert main.PAGES["marketplace"] == "https://mfd.verseguide.com/#/marketplace"


def test_tablet_instructions_work_without_pairing_or_setup(monkeypatch):
    host = SimpleNamespace(Skill=HostSkill, tool=lambda **options: lambda method: method)
    monkeypatch.setitem(sys.modules, "skills.skill_base", host)
    main = SimpleNamespace(**run_module("wingman_navigation.main"))
    pilot = SimpleNamespace(name="Scout", commands=Commands())
    skill = main.WingmanNavigation(None, None, pilot)
    link = AsyncMock(side_effect=AssertionError("Help must not contact VerseMFD"))
    worker = AsyncMock(side_effect=AssertionError("Help must not run setup"))
    monkeypatch.setattr(main.transport, "request", link)
    monkeypatch.setattr(asyncio, "to_thread", worker)

    async def exercise():
        await skill.on_add_user_message("Scout, how do I connect my tablet to VerseMFD?")
        (command,) = pilot.commands.all()
        parameters = command.actions[0].skill_action.parameters
        assert await command.func(**parameters) == main._TABLET_HELP
        assert not pilot.commands.all()

        pilot.commands = None  # Older hosts use the normal tool without instant commands.
        await skill.on_add_user_message("Set up my navigation tablet")
        assert "topic 'request'" in await skill.get_prompt()
        assert await skill.navigation_tool() == (main._TABLET_HELP, main._TABLET_HELP)
        assert await skill.get_prompt() is None

        await skill.on_add_user_message("Navigation help")
        assert await skill.navigation_tool() == (main._HELP, main._HELP)

    asyncio.run(exercise())
    link.assert_not_awaited()
    worker.assert_not_awaited()
