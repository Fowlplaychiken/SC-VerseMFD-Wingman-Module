"""Build optional, manual Starbuck displays without reading device settings."""

import json
from copy import deepcopy
from pathlib import Path


_SOURCE = Path(__file__).with_name("starbuck.json")
_ROLES = {
    "starbuck-pilot": (
        "Starbuck Pilot",
        "Manual flight deck. Same tabs as Operations, with an independent page selection.",
    ),
    "starbuck-ops": (
        "Starbuck Operations",
        "Second flight deck. Keep a route, contract or Wingman controls open beside Pilot.",
    ),
    "starbuck-phone": (
        "Starbuck Phone",
        "Landscape controls for Wilma, timers, radio and stations, plus ship status.",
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


def templates() -> dict[str, dict]:
    """Return portable MFD envelopes keyed by template ID, one per device role."""
    source = json.loads(_SOURCE.read_text(encoding="utf-8"))
    base = source["mfd"]
    pages = {page["id"]: page for page in base["pages"]}
    if len(pages) != len(base["pages"]):
        raise ValueError("Duplicate Starbuck page ID")

    result = {}
    for key, (name, description) in _ROLES.items():
        phone = key == "starbuck-phone"
        if phone:
            selected = [
                _pair("Wilma", "bell", ["wingman-wilma", "wingman-timers"], [5, 4], 5),
                _pair("Radio", "radio", ["wingman-radio", "wingman-volume"], [7, 4], 6),
                _pair("Stations", "disc", ["wingman-presets", "wingman-watch"], [5, 4], 5),
                _pair("Status", "shield", ["ship-status-shields", "ship-status-warnings"], [8, 8], 9),
            ]
        else:
            # Two distinct displays, same muscle memory. A tap changes one screen only.
            selected = deepcopy(base["pages"])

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
