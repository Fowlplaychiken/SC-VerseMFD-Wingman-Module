"""Build optional, manual Flight Deck displays without reading device settings."""

import json
from copy import deepcopy
from pathlib import Path


_SOURCE = Path(__file__).with_name("flight-deck.json")
_ROLES = {
    "flight-deck-pilot": (
        "Pilot",
        "Keep the selected page on screen, even when you change seats.",
    ),
    "flight-deck-ops": (
        "Operations",
        "Open a second independent view of the same instruments.",
    ),
    "flight-deck-compact": (
        "Compact",
        "Large controls for warnings, timers, music and ship status on a smaller screen.",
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
        raise ValueError("Duplicate Flight Deck page ID")

    result = {}
    for key, (name, description) in _ROLES.items():
        phone = key == "flight-deck-compact"
        if phone:
            selected = [
                _pair("Wilma", "bell", ["wingman-wilma", "wingman-timers"], [5, 4], 5),
                {
                    "id": "phone-radio", "name": "Radio", "icon": "radio",
                    "panels": ["wingman-audio"],
                    "sizes": {"wingman-audio": [16, 6]},
                    "trees": {"wide": {"shape": 16 / 9, "root": "wingman-audio"}},
                },
                _pair("Watch", "shield-alert", ["wingman-watch", "cockpit-vitals"], [5, 5], 5),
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
                # Keep phone navigation clear of the Home indicator. VerseMFD
                # sizes the tab strip independently of the instruments.
                **({"tabs_side": "top", "tabs_size": 3} if phone else {"tabs_side": ""}),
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
