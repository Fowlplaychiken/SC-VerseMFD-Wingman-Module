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
    def test_same_layouts_with_bundled_modules_or_marketplace_dependency(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "payload", return_value={
            "wingman-controls/module.json": b"controls",
            "wingman-flight/module.json": b"flight",
            "wingman-nav/module.json": b"optional bridge",
        }):
            bundle = build.build_display(b"", Path(tmp))
            layouts = build.build_display(b"", Path(tmp), templates_only=True)
            with ZipFile(bundle) as original, ZipFile(layouts) as extra:
                files = {"mfds/flight-deck.json": (ROOT / "layout/flight-deck.json").read_bytes(),
                         **station_files()}
                manifest = json.loads(original.read("vmfd.json"))
                alternate = json.loads(extra.read("vmfd.json"))
                self.assertEqual((manifest["id"], manifest["kind"]), ("flight-deck", "mfd"))
                self.assertEqual((alternate["id"], alternate["kind"]), ("flight-deck-layouts", "mfd"))
                self.assertEqual(alternate["needs"], [*manifest["needs"], {
                    "kind": "module", "id": build.MARKET_CONTROLS, "version": "0.1.2"}])
                self.assertEqual(set(original.namelist()), {
                    "vmfd.json", "modules/wingman-controls/module.json",
                    "modules/wingman-flight/module.json", *files,
                })
                self.assertEqual(set(extra.namelist()), {"vmfd.json", *files})
                for name, expected in files.items():
                    self.assertEqual(original.read(name), expected)
                    self.assertEqual(extra.read(name), expected)

    def test_portable_files_have_distinct_manual_displays(self):
        files = station_files()
        self.assertEqual(files, station_files())
        names = {
            "flight-deck-pilot": "Pilot",
            "flight-deck-ops": "Operations",
            "flight-deck-compact": "Compact",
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
                self.assertEqual(mfd["design_for"], "size:1280x720" if key == "flight-deck-compact"
                                 else "size:1280x800")
                self.assertTrue(mfd["tabs"] and mfd["swipe"])
                self.assertEqual(mfd["logic"], {"on": False})

        data["flight-deck-compact"]["mfd"]["look"]["off"].append("test")
        self.assertNotIn("test", data["flight-deck-pilot"]["mfd"]["look"]["off"])
        self.assertNotIn("test", templates()["flight-deck-compact"]["mfd"]["look"]["off"])

    def test_both_tablets_have_the_same_controls_and_independent_pages(self):
        base = json.loads((ROOT / "layout" / "flight-deck.json").read_text(encoding="utf-8"))["mfd"]
        self.assertTrue(base["logic"]["on"])
        data = templates()
        pilot = data["flight-deck-pilot"]["mfd"]
        ops = data["flight-deck-ops"]["mfd"]
        self.assertEqual(pilot["pages"], base["pages"])
        self.assertEqual(ops["pages"], pilot["pages"])
        self.assertNotEqual(pilot["name"], ops["name"])
        self.assertFalse(pilot["logic"]["on"] or ops["logic"]["on"])
        pilot["pages"][0]["panels"].clear()
        self.assertTrue(ops["pages"][0]["panels"])
        self.assertEqual([p["name"] for p in data["flight-deck-compact"]["mfd"]["pages"]],
                         ["Wilma", "Radio", "Stations", "Status"])

    def test_phone_pairs_native_cards_and_keeps_status_read_only(self):
        pages = templates()["flight-deck-compact"]["mfd"]["pages"]
        for page, names in zip(pages, (("wilma", "timers"), ("radio", "volume"), ("presets", "watch"))):
            ids = ["wingman-" + name for name in names]
            self.assertEqual(page["panels"], ids)
            self.assertEqual(page["trees"]["wide"]["shape"], 16 / 9)
            row = page["trees"]["wide"]["root"]
            self.assertEqual(row["row"], ids)
            self.assertEqual(row["shares"], [page["sizes"][panel][0] for panel in ids])
            self.assertTrue(row["pin"])
            commands = set()
            for folder, key, share in zip(names, ids, row["shares"]):
                card = json.loads((PANELS / folder / "panel.json").read_text(encoding="utf-8"))
                self.assertEqual(card["id"], key)
                for nominal, placed in zip(card["size"], page["sizes"][key]):
                    self.assertLessEqual(nominal / 2, placed)
                    self.assertLessEqual(placed, 2 * nominal)
                # Conservative landscape phone body with the tab and title already removed.
                width = 590 * share / sum(row["shares"]) - 16
                for taps, w, h in phone_buttons(card["widgets"], width, 196):
                    # The four numeric level presets share one strip. The original controls
                    # retain their full-width touch targets in exactly the same positions.
                    stepped = taps[0]["command"].startswith("level_")
                    self.assertGreaterEqual(w, 46 if stepped else 82)
                    self.assertGreaterEqual(h, 48)
                    self.assertEqual(len(taps), 1)
                    self.assertEqual(taps[0]["plugin"], "wingman-controls")
                    commands.add(taps[0]["command"])
            self.assertTrue(commands)
            if page["id"] == "phone-wilma":
                self.assertTrue({"timer_5", "timer_15", "timers_status", "wilma_status"} <= commands)
        status = pages[-1]
        panels = ["ship-status-shields", "ship-status-warnings"]
        self.assertEqual(status["id"], "phone-status")
        self.assertEqual(status["panels"], panels)
        self.assertEqual(status["sizes"], {panel: [8, 9] for panel in panels})
        self.assertEqual(status["trees"]["wide"], {
            "shape": 16 / 9, "root": {"row": panels, "pin": True, "shares": [8, 8]},
        })
