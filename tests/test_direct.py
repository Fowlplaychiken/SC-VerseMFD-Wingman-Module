"""Wingman's public command facade, with a minimal in-memory command list."""
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase

from wingman_navigation.direct import DirectCommand
from wingman_navigation.orders import parse


class Commands:
    def __init__(self):
        self.commands = []

    def all(self):
        return tuple(self.commands)

    def remove(self, name):
        self.commands[:] = [item for item in self.commands if item.name != name]

    def add_skill_command(self, name, func, *, instant_phrases, respond):
        self.commands.append(NS(name=name, instant_activation=instant_phrases,
                                actions=[NS(skill_action=NS())], respond=respond, func=func))


class DirectTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.owner = Commands()
        self.direct = DirectCommand()
        self.addCleanup(self.direct.release)

    def offer(self, message):
        self.direct.offer(self.owner, message, parse(message, pilot="Scout"),
                          17, self.offer, pilot="Scout")

    async def test_native_command_is_bound_only_to_a_matching_turn(self):
        for message in ["Scout, open VerseGuide Desktop.", "Scout, route ETA?", "Scout, start navigation.",
                        "Target heading", "Show my route", "Turn on the planetary radar",
                        "Scout, turn off the heading guide", "Which way to my destination?"]:
            with self.subTest(message=message):
                self.offer(message)
                (cmd,) = self.owner.all()
                self.assertEqual(cmd.instant_activation, [message])
                self.assertEqual(cmd.actions[0].skill_action.parameters, {"turn": 17})
                self.assertEqual(cmd.respond, "speak")
                self.offer("Never open VerseGuide Desktop.")
                self.assertFalse(self.owner.all())

    async def test_only_the_configured_callsign_matches_as_an_address(self):
        for pilot in ("Blue Leader", "Echo.3", "Rook", "L’Aube"):
            with self.subTest(pilot=pilot):
                self.assertIsNotNone(parse(f"{pilot}, open VerseGuide Desktop.", pilot=pilot))
                self.assertIsNone(parse(f"{pilot}s, open VerseGuide Desktop.", pilot=pilot))
        self.assertIsNone(parse("EchoX3, open VerseGuide Desktop.", pilot="Echo.3"))

    async def test_general_requests_and_wrong_addressee_are_left_alone(self):
        for message in ("Aurora, open VerseGuide", "Scout, are you connected?", "status",
                        "are we there yet?", "Don't open VerseGuide", "Heading",
                        "Install VerseMFD and clear my route.", "Remind me to show my route"):
            self.offer(message)
            self.assertEqual(self.owner.all(), (), message)

    async def test_existing_user_bindings_win_and_replacements_survive(self):
        original = NS(name="Custom", instant_activation=["Open VerseGuide Desktop!"])
        self.owner.commands.append(original)
        self.offer("Hey Scout, open VerseGuide Desktop.")
        self.assertEqual(self.owner.all(), (original,))
        self.offer("Scout, show directions.")
        self.assertEqual(len(self.owner.all()), 2)
        replacement = NS(name=self.owner.all()[1].name, instant_activation=None)
        self.owner.commands[1] = replacement
        self.direct.release()
        self.assertEqual(self.owner.all(), (original, replacement))

    async def test_cancelled_dispatch_expires_without_touching_newer_turn(self):
        self.offer("Open VerseGuide.")
        (first,) = self.owner.all()
        self.offer("Open Verse MFD.")
        self.direct._expire(first)
        self.assertEqual(len(self.owner.all()), 1)
        self.direct._expire(self.owner.all()[0])
        self.assertEqual(self.owner.all(), ())
        self.assertIsNone(self.direct.revision)
