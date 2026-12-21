"""Offline checks for two independent tablets and a landscape phone."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import build
from layout.stations import station_files, templates


ROOT = Path(__file__).resolve().parents[1]
PANELS = ROOT / "wingman_navigation" / "wingman-controls" / "panels"


def phone_buttons(widgets, width=640, height=300):
    """Estimate targets for a small usable panel body, allowing for frame chrome."""
    for widget in widgets:
        _, _, w, h = widget["rect"]
        if widget["type"] == "frame":
            yield from phone_buttons(widget["widgets"], width * w - 32, height * h - 52)
        elif widget["type"] == "button":
            yield widget["tap"], width * w, height * h


class StationTests(unittest.TestCase):
    def test_import_is_complete_and_separate_from_the_single_display(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "payload", return_value={
            "wingman-controls/module.json": b"controls",
            "wingman-flight/module.json": b"flight",
            "wingman-nav/module.json": b"optional bridge",
        }):
            single = build.build_display(b"", Path(tmp))
            stations = build.build_display(b"", Path(tmp), stations=True)
            with ZipFile(single) as original, ZipFile(stations) as extra:
                self.assertEqual(original.read("mfds/starbuck.json"), (ROOT / "layout/starbuck.json").read_bytes())
                self.assertEqual(json.loads(original.read("vmfd.json"))["id"], "starbuck")
                manifest = json.loads(extra.read("vmfd.json"))
                self.assertEqual((manifest["id"], manifest["kind"]), ("starbuck-stations", "mfd"))
                self.assertEqual(manifest["needs"], json.loads(original.read("vmfd.json"))["needs"])
                files = station_files()
                self.assertEqual(set(extra.namelist()), {
                    "vmfd.json", "modules/wingman-controls/module.json",
                    "modules/wingman-flight/module.json", *files,
                })
                for name, expected in files.items():
                    self.assertEqual(extra.read(name), expected)

    def test_portable_files_have_distinct_manual_displays(self):
        files = station_files()
        self.assertEqual(files, station_files())
        names = {
            "starbuck-pilot": "Starbuck Pilot",
            "starbuck-ops": "Starbuck Operations",
            "starbuck-phone": "Starbuck Phone",
        }
        self.assertEqual(set(files), {f"mfds/{key}.json" for key in names})
        data = templates()
        for key, name in names.items():
            with self.subTest(role=key):
                payload = json.loads(files[f"mfds/{key}.json"].decode("utf-8"))
                self.assertEqual(payload, data[key])
                self.assertEqual((payload["format"], payload["kind"]), (1, "versemfd-mfd"))
                self.assertEqual(payload["name"], name)
                self.assertEqual(payload["panels"], {})
                self.assertEqual(payload["themes"], {})
                mfd = payload["mfd"]
                self.assertEqual(mfd["name"], name)
                self.assertFalse({"id", "on", "screen"} & (payload.keys() | mfd.keys()))
                self.assertFalse(mfd["design_portrait"])
                self.assertEqual(mfd["design_for"], "size:1280x720" if key == "starbuck-phone"
                                 else "size:1280x800")
                self.assertTrue(mfd["tabs"] and mfd["swipe"])
                self.assertEqual(mfd["logic"], {"on": False})

        data["starbuck-phone"]["mfd"]["look"]["off"].append("test")
        self.assertNotIn("test", data["starbuck-pilot"]["mfd"]["look"]["off"])
        self.assertNotIn("test", templates()["starbuck-phone"]["mfd"]["look"]["off"])

    def test_role_pages_cover_the_original_once_without_changing_the_instruments(self):
        base = json.loads((ROOT / "layout" / "starbuck.json").read_text(encoding="utf-8"))["mfd"]
        self.assertTrue(base["logic"]["on"])
        original = {page["id"]: page for page in base["pages"]}
        roles = templates()
        used = []
        for key, titles in (
            ("starbuck-pilot", ["Flight", "HUD", "Combat", "Land", "Quantum", "Assists"]),
            ("starbuck-ops", ["Nav", "Route", "Jobs", "Systems", "Mining", "Salvage",
                              "Crew", "On foot", "Info"]),
            ("starbuck-phone", ["Wilma", "Radio", "Stations", "Status"]),
        ):
            pages = roles[key]["mfd"]["pages"]
            self.assertEqual([p["name"] for p in pages], titles)
            for page in pages:
                page_id = page["id"]
                if page_id == "phone-status":
                    self.assertEqual(key, "starbuck-phone")
                    continue
                used.append(page_id)
                expected = original[page_id]
                if key == "starbuck-phone":
                    expected["trees"]["wide"]["shape"] = 16 / 9
                if page_id == "session":
                    expected["name"] = "Info"
                self.assertEqual(page, expected)
        self.assertCountEqual(used, original.keys())

    def test_phone_keeps_each_deck_full_size_and_status_read_only(self):
        pages = templates()["starbuck-phone"]["mfd"]["pages"]
        for page, folder in zip(pages, ("alerts", "controls", "stations")):
            deck = json.loads((PANELS / folder / "panel.json").read_text(encoding="utf-8"))
            self.assertEqual(deck["size"], [16, 9])
            self.assertEqual(page["panels"], [deck["id"]])
            self.assertEqual(page["sizes"], {deck["id"]: deck["size"]})
            self.assertEqual(page["trees"]["wide"], {"shape": 16 / 9, "root": deck["id"]})
            commands = set()
            for taps, width, height in phone_buttons(deck["widgets"]):
                self.assertGreaterEqual(width, 100)
                self.assertGreaterEqual(height, 48)
                self.assertEqual(len(taps), 1)
                self.assertEqual(taps[0]["plugin"], "wingman-controls")
                commands.add(taps[0]["command"])
            self.assertTrue(commands)
            if folder == "alerts":
                self.assertTrue({"timer_5", "timer_15", "timers_status", "wilma_status"} <= commands)
        status = pages[-1]
        panels = ["ship-status-shields", "ship-status-warnings"]
        self.assertEqual(status["id"], "phone-status")
        self.assertEqual(status["panels"], panels)
        self.assertEqual(status["sizes"], {panel: [8, 9] for panel in panels})
        self.assertEqual(status["trees"]["wide"], {
            "shape": 16 / 9, "root": {"row": panels, "pin": True, "shares": [8, 8]},
        })
