"""Offline checks for the portable Flight Deck MFD template."""

import json
import unittest
from pathlib import Path

from layout.crew import crew_templates


TEMPLATE = Path(__file__).resolve().parents[1] / "layout" / "flight-deck.json"
# IDs reviewed against the shipped VerseMFD panels. An added panel needs a
# deliberate review of the buttons it brings to the tablet.
STOCK = set("""
    assists-feedback assists-ifcs assists-limiter assists-options cockpit-actions
    cockpit-assists cockpit-body cockpit-instruments-gforce cockpit-power cockpit-speed
    cockpit-fuel cockpit-vitals
    cockpit-wallet combat-alerts combat-countermeasures combat-fire combat-turrets
    combat-weapons flight-altitude flight-boost flight-density flight-fuel
    flight-heading flight-landing flight-lights flight-ship flight-speed
    mining-laser salvage-heads session-contract session-diagnostics session-info
    session-performance session-quantum session-zone ship-status-flight
    ship-status-shields ship-status-warnings ship-status-weapons systems-hull
    systems-operator systems-scanning systems-shields systems-warnings you-air
    you-emotes you-gravity you-intoxication you-movement you-outside you-pressure
    you-radiation you-seat you-tracking
""".split())
GUIDE = {"verseguide-" + suffix for suffix in (
    "daytime", "destination", "extras", "heading", "heading-guide", "location",
    "overlays", "route", "steer", "steps", "target",
)}


def choose(node, state):
    """Walk the template's documented match, is, page and last-pick branches."""
    kind = node["kind"]
    if kind == "page":
        return node["page"]
    if kind == "pick":
        return None
    if kind == "match":
        value = state.get(node["bind"])
        for case in node["cases"]:
            if case["value"] == value:
                return choose(case["node"], state)
    elif kind == "if":
        checks = []
        for condition in node["conds"]:
            if condition["op"] != "is":
                raise ValueError(condition)
            checks.append(state.get(condition["bind"]) == condition["value"])
        if (any if node["any"] else all)(checks):
            return choose(node["then"], state)
    else:
        raise ValueError(kind)
    return choose(node["else"], state)


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        cls.mfd = cls.file["mfd"]
        cls.pages = {page["id"]: page for page in cls.mfd["pages"]}

    def test_portable_template_and_dependencies(self):
        self.assertEqual((self.file["format"], self.file["kind"]), (1, "versemfd-mfd"))
        self.assertEqual(self.file["name"], self.mfd["name"])
        self.assertEqual(self.file["panels"], {})
        self.assertEqual(self.file["themes"], {})
        self.assertFalse({"id", "screen", "on"} & self.mfd.keys())
        self.assertEqual(self.mfd["design_for"], "size:1280x800")
        self.assertFalse(self.mfd["design_portrait"])
        self.assertTrue(self.mfd["tabs"] and self.mfd["swipe"])
        self.assertEqual(len(self.pages), len(self.mfd["pages"]))
        self.assertEqual(len(self.pages), 15)
        self.assertEqual(self.mfd["look"], {"theme": "default", "mode": "", "off": []})
        self.assertEqual(self.pages["hud"]["panels"], ["fleetyards-hud"])
        all_ids = {panel for page in self.pages.values() for panel in page["sizes"]}
        page = self.pages["wingman"]
        wingman = {"wingman-" + name for name in ("audio", "wilma", "timers", "watch")}
        self.assertEqual(set(page["panels"]), wingman | {"cockpit-vitals", "cockpit-fuel", "ship-status-shields"})
        self.assertEqual(page["sizes"]["wingman-audio"], [16, 3])
        self.assertTrue({"wingman-radio", "wingman-presets", "wingman-volume"}.isdisjoint(page["panels"]))
        for card in wingman:
            src = TEMPLATE.parents[1] / "wingman_navigation" / "wingman-controls" / "panels"
            descriptor = json.loads((src / card.removeprefix("wingman-") / "panel.json").read_text(encoding="utf-8"))
            self.assertEqual(descriptor["id"], card)
            self.assertEqual(page["sizes"][card], descriptor["size"])
        navigation = self.pages["nav"]["panels"] + self.pages["route"]["panels"]
        self.assertCountEqual(navigation, GUIDE | {"flight-altitude", "ship-status-flight"})
        self.assertEqual(all_ids, STOCK | GUIDE | wingman | {"fleetyards-hud"})

    def test_fast_access_and_context_specific_controls(self):
        self.assertEqual([p["name"] for p in self.mfd["pages"][:6]],
                         ["Flight", "Land", "Nav", "Route", "Jobs", "Wingman"])
        self.assertEqual(self.pages["jobs"]["panels"][0], "session-contract")
        self.assertTrue({"session-quantum", "cockpit-fuel", "session-zone", "verseguide-location"}
                        <= set(self.pages["jobs"]["panels"]))
        self.assertTrue({"flight-altitude", "ship-status-flight", "verseguide-steer"}
                        <= set(self.pages["nav"]["panels"]))
        self.assertTrue({"verseguide-overlays", "verseguide-extras", "verseguide-route"}
                        <= set(self.pages["route"]["panels"]))
        crew = self.pages["crew"]
        self.assertEqual(crew["when"], {
            "bind": "actor.state.locomotion", "op": "not", "value": "ON_FOOT"
        })
        self.assertIn("combat-turrets", crew["panels"])
        self.assertEqual(crew["other"], ["you-emotes", "you-tracking", "cockpit-vitals",
                                         "wingman-wilma", "wingman-timers"])
        self.assertTrue({"you-tracking", "ship-status-warnings", "wingman-wilma", "wingman-timers"}
                        <= set(crew["panels"]))
        assists = self.pages["assists"]
        self.assertEqual(assists["when"], {
            "bind": "force_feedback.angular.x.damping", "op": "not", "value": ""
        })
        self.assertEqual(set(assists["panels"]) - set(assists["other"]), {"assists-feedback"})
        self.assertEqual(set(assists["other"]) - set(assists["panels"]),
                         {"cockpit-speed", "cockpit-instruments-gforce"})

    def test_each_wide_tree_tiles_one_screen_in_reading_order(self):
        def measure(node, sizes, visited):
            if isinstance(node, str):
                visited.append(node)
                width, height = sizes[node]
                self.assertGreaterEqual(min(width, height), 1)
                return width, height
            axis = "row" if "row" in node else "col"
            self.assertEqual(set(node), {axis, "pin", "shares"})
            self.assertIs(node["pin"], True)
            cells = [measure(child, sizes, visited) for child in node[axis]]
            self.assertGreaterEqual(len(cells), 2)
            widths, heights = zip(*cells)
            spans, cross = (widths, heights) if axis == "row" else (heights, widths)
            self.assertEqual(list(spans), node["shares"])
            self.assertEqual(len(set(cross)), 1)
            return (sum(widths), heights[0]) if axis == "row" else (widths[0], sum(heights))

        crew = next(p for p in crew_templates()["crew-deck"]["mfd"]["pages"] if p["id"] == "crew")
        for page in [*self.pages.values(), crew]:
            self.assertEqual(set(page["panels"] + page.get("other", [])), set(page["sizes"]))
            variants = [("panels", "trees")]
            if page.get("when"):
                variants.append(("other", "other_trees"))
            for panel_key, tree_key in variants:
                with self.subTest(page=page["id"], variant=panel_key):
                    tree = page[tree_key]["wide"]
                    self.assertEqual(tree["shape"], 1.6)
                    visited = []
                    width, height = measure(tree["root"], page["sizes"], visited)
                    self.assertEqual(visited, page[panel_key])
                    self.assertEqual(len(set(visited)), len(visited))
                    self.assertTrue(1.55 <= width / height <= 1.8)

    def test_automatic_pages_and_priority(self):
        logic = self.mfd["logic"]
        self.assertTrue(logic["on"])
        self.assertEqual(logic["wait_ms"], 1000)
        seated = {"game.state": "IN_GAME", "actor.state.locomotion": "SEATED"}
        combat = {**seated, "vehicle.state.master_mode.mode": "SCM"}
        landing = {**combat, "vehicle.state.flight.state.gear": "DEPLOYING"}
        jump = {**landing, "vehicle.state.quantum_travel.state": "ALIGNING"}
        for expected, state in (
            ("session", {}),
            ("session", {**jump, "game.state": "MENU"}),
            (None, {"game.state": "IN_GAME"}),
            ("onfoot", {**jump, "actor.state.locomotion": "EVA"}),
            ("onfoot", {**jump, "actor.state.locomotion": "ON_FOOT"}),
            ("flight", seated),
            ("combat", combat),
            ("combat", {**seated, "vehicle.state.master_mode.mode": "STEALTH"}),
            ("landing", landing),
            ("landing", {**combat, "vehicle.state.flight.state.gear": "DEPLOYED"}),
            ("jobs", jump),
            ("jobs", {**landing, "vehicle.state.quantum_travel.state": "TRAVELING"}),
            ("mining", {**jump, "actor.state.operator_mode": "MINING"}),
            ("salvage", {**jump, "actor.state.operator_mode": "SALVAGE"}),
            ("combat", {**jump, "actor.state.operator_mode": "TURRET"}),
        ):
            with self.subTest(state=state):
                self.assertEqual(choose(logic["root"], state), expected)
                if expected is not None:
                    self.assertIn(expected, self.pages)
