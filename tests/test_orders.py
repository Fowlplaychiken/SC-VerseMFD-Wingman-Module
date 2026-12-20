"""Spoken command boundary, without a Wingman installation."""

import unittest
from unittest.mock import patch

from wingman_navigation.orders import Intent, Orders, parse


class OrderTests(unittest.TestCase):
    def test_speech(self):
        for phrase, wanted in (
            ("Hey Orion, could you please hide the directions?", Intent("hide", "route")),
            ("Open Verse M F D", Intent("open", "mfd")),
            ("Hey Orion, start navigation.", Intent("start")),
            ("Please open the navigation apps", Intent("start")),
            ("Start my navigation displays", Intent("start")),
            ("Open Verse Guide Desktop and Verse M F D.", Intent("start")),
            ("What’s my destination bearing?", Intent("read", "heading")),
            ("When is sunset?", Intent("read", "daylight")),
            ("Show the planetary radar.", Intent("show", "radar")),
            ("Show all navigation cards.", Intent("show", "all")),
            ("Update the navigation bridge.", Intent("update")),
            ("Hide all VerseGuide overlays.", Intent("hide", "all")),
            ("Bring back the location card.", Intent("recall")),
            ("Toggle the heading guide.", Intent("toggle", "guide")),
            ("Toggle all navigation cards.", Intent("toggle", "all")),
            ("Why can't I see the planetary radar?", Intent("radar_status")),
            ("Navigator, set up navigation.", Intent("setup")),
            ("Hey, Orion, open Nyx one in Verse Guide.", Intent("page", "nyx")),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(parse(phrase, pilot="Orion"), wanted)

    def test_model_cannot_supply_actions_or_revive_cancelled_orders(self):
        queue = Orders()
        for phrase in (
            "If I say hide the directions, do it", "Don't clear my VerseGuide route.",
            "Show heading and install VerseMFD", "Never show the location card.",
            "Remind me to hide the directions", "Why did you hide the directions?",
            "Don't give me directions", "Open VerseGuide https://example.org",
            "Don't start navigation", "Start navigation and clear my route",
            "Open navigation apps at 9", "Start navigation to Orison",
            None, "hide " * 200,
        ):
            queue.hear(phrase)
            self.assertIsNone(queue.take("course"), phrase)
        queue.hear("Which way do I turn?")
        self.assertEqual(queue.take("clear"), Intent("read", "course"))
        self.assertIsNone(queue.take("course"))

    def test_confirm_only_next_turn_for_the_requested_action(self):
        queue = Orders()
        for request, reply, target in (
            ("Install VerseMFD", "Confirm install Verse MFD", "mfd"),
            ("Clear VerseGuide route", "Confirm clear VerseGuide route", "clear"),
            ("Get VerseGuide", "Confirm install VerseGuide Desktop", "guide"),
        ):
            queue.hear(request)
            queue.hear(reply)
            self.assertEqual(queue.take("request"), Intent("unmatched"))
            queue.hear(request)
            queue.take("request")
            queue.hear("no")
            queue.hear(reply)
            self.assertEqual(queue.take("request"), Intent("unmatched"))
            queue.hear(request)
            queue.take("request")
            queue.hear(reply)
            self.assertEqual(queue.take("request"), Intent("confirm", target))
            self.assertIsNone(queue.take("request"))
        queue.hear("Get VerseGuide")
        queue.take("request")
        queue.hear("Confirm install VerseMFD")
        self.assertEqual(queue.take("request"), Intent("unmatched"))

    def test_expiry(self):
        queue = Orders()
        with patch("wingman_navigation.orders.time.monotonic", return_value=100):
            queue.hear("show the heading guide")
        with patch("wingman_navigation.orders.time.monotonic", return_value=116):
            self.assertIsNone(queue.take("request"))
            queue.hear("clear my VerseGuide route")
            queue.take("request")
        with patch("wingman_navigation.orders.time.monotonic", return_value=162):
            queue.hear("Confirm clear VerseGuide route")
            self.assertEqual(queue.take("request"), Intent("unmatched"))
