"""Optional display templates that put Voice Comms next to crew instruments."""

from copy import deepcopy
import json

from .stations import _SOURCE, _pair, templates


VOICE = "voice-comms-panel"


def _add_voice(page: dict) -> None:
    """Rebalance the two Crew views. Preserve all stock panels and their bindings."""
    flight = page["trees"]["wide"]["root"]["col"][2]
    foot = page["other_trees"]["wide"]["root"]
    if (flight["shares"] != [22, 18] or foot["shares"] != [22, 18]
            or flight["row"][0]["col"][0]["row"] != ["combat-turrets", "systems-scanning"]
            or foot["row"][1]["col"] != ["cockpit-vitals", "wingman-wilma", "wingman-timers"]):
        raise ValueError("Check the Crew template before adding Voice Comms")
    page["sizes"].update({
        "combat-turrets": [8, 6], "systems-scanning": [8, 6], "you-tracking": [16, 6],
        "wingman-wilma": [12, 6], "wingman-timers": [12, 6], "cockpit-vitals": [24, 12],
        "you-emotes": [16, 18], VOICE: [12, 12],
    })
    page["panels"].append(VOICE)
    flight["row"][0]["col"][0]["shares"] = [8, 8]
    flight["shares"] = [16, 12, 12]
    flight["row"].append(VOICE)

    foot["shares"] = [16, 24]
    foot["row"][1] = {
        "col": ["cockpit-vitals", {
            "row": [deepcopy(flight["row"][1]), VOICE], "pin": True, "shares": [12, 12],
        }],
        "pin": True, "shares": [12, 12],
    }
    page["other"].append(VOICE)


def crew_templates() -> dict[str, dict]:
    """Create new templates, never import a device's settings or module code."""
    originals = {"flight-deck": json.loads(_SOURCE.read_text(encoding="utf-8")), **templates()}
    output = {}
    for key, original in originals.items():
        display = deepcopy(original)
        mfd = display["mfd"]
        name = "Crew Deck" if key == "flight-deck" else "Crew " + mfd["name"]
        display["name"] = mfd["name"] = name
        if key == "flight-deck-compact":
            # Keep the full-width station strip. The two square cards fit side by side.
            mfd["pages"].insert(2, _pair("Crew", "users", [VOICE, "cockpit-vitals"], [5, 5], 5))
            display["description"] = "A landscape phone display with Voice Comms alongside vitals."
        else:
            (page,) = [p for p in mfd["pages"] if p["id"] == "crew"]
            _add_voice(page)
            display["description"] = "Voice Comms on the Crew tab. " + original["description"]
        output[key.replace("flight-deck", "crew-deck", 1)] = display
    return output
