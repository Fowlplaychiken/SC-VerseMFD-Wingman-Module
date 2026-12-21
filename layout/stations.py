"""Build optional, manual Starbuck displays without reading device settings."""

import json
from copy import deepcopy
from pathlib import Path


_SOURCE = Path(__file__).with_name("starbuck.json")
_ROLES = {
    "starbuck-pilot": (
        "Starbuck Pilot",
        "Flight instruments, ship HUD, combat, landing, quantum travel and assists.",
        ("flight", "hud", "combat", "landing", "quantum", "assists"),
    ),
    "starbuck-ops": (
        "Starbuck Operations",
        "Navigation, Wingman controls, contracts, systems, industry, crew, suit and session information.",
        ("nav", "route", "jobs", "wingman", "systems", "mining", "salvage", "crew", "onfoot", "session"),
    ),
    "starbuck-phone": (
        "Starbuck Phone",
        "Landscape controls for Wilma, timers, radio and stations, plus ship status.",
        (),
    ),
}


def _pair(name: str, icon: str, panels: list[str], widths: list[int], height: int) -> dict:
    """Allocate enough room for a row of two independently resizable panels."""
    return {
        "id": "phone-" + name.lower(),
        "name": name,
        "icon": icon,
        "panels": panels,
        "sizes": {panel: [width, height] for panel, width in zip(panels, widths)},
        "trees": {"wide": {
            "shape": 16 / 9,
            "root": {"row": panels.copy(), "pin": True, "shares": widths},
        }},
    }


def _watch() -> dict:
    instruments = ["ship-status-shields", "ship-status-warnings"]
    controls = ["wingman-wilma", "wingman-timers"]
    return {
        "id": "watch", "name": "Watch", "icon": "bell",
        "panels": instruments + controls,
        "sizes": {**{p: [8, 6] for p in instruments}, **{p: [8, 4] for p in controls}},
        "trees": {"wide": {"shape": 1.6, "root": {
            "col": [{"row": row, "pin": True, "shares": [8, 8]} for row in (instruments, controls)],
            "pin": True, "shares": [6, 4],
        }}},
    }


def templates() -> dict[str, dict]:
    """Return portable MFD envelopes keyed by template ID, one per device role."""
    source = json.loads(_SOURCE.read_text(encoding="utf-8"))
    base = source["mfd"]
    pages = {page["id"]: page for page in base["pages"]}
    if len(pages) != len(base["pages"]):
        raise ValueError("Duplicate Starbuck page ID")

    result = {}
    for key, (name, description, ids) in _ROLES.items():
        selected = [deepcopy(pages[page_id]) for page_id in ids]
        phone = key == "starbuck-phone"
        if phone:
            selected = [
                _pair("Wilma", "bell", ["wingman-wilma", "wingman-timers"], [5, 4], 5),
                _pair("Radio", "radio", ["wingman-radio", "wingman-volume"], [7, 4], 6),
                _pair("Stations", "disc", ["wingman-presets", "wingman-chatter"], [5, 4], 5),
                _pair("Status", "shield", ["ship-status-shields", "ship-status-warnings"], [8, 8], 9),
            ]
        elif key == "starbuck-pilot":
            selected.insert(2, _watch())
        elif key == "starbuck-ops":
            # Session diagnostics are available by hand even away from the menu.
            next(page for page in selected if page["id"] == "session")["name"] = "Info"

        # New MFD assigns a free ID and leaves screen selection to the pilot.
        # No page rule may redirect a device away from its operator's selection.
        result[key] = {
            "format": 1,
            "kind": "versemfd-mfd",
            "name": name,
            "author": source["author"],
            "license": source["license"],
            "description": description,
            "mfd": {
                "name": name,
                "design_for": "size:1280x720" if phone else base["design_for"],
                "design_portrait": False,
                "look": deepcopy(base["look"]),
                "tabs": True,
                "tabs_side": "",
                "swipe": True,
                "scale": 1,
                "header": "",
                "pages": selected,
                "logic": {"on": False},
            },
            "panels": {},
            "themes": {},
        }
    return result


def station_files() -> dict[str, bytes]:
    """Return the MFD payloads for the optional archive, without writing files."""
    return {
        f"mfds/{key}.json": (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        for key, data in templates().items()
    }
