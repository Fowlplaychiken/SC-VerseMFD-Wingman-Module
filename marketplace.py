"""Export the original add-ons for offline VerseMFD Marketplace review."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from build import ROOT, SKILL, _archive
from wingman_navigation import setup
from wingman_navigation.setup import MARKET_CONTROLS, MARKET_FLIGHT, MARKET_NAV

DEFAULT_MODULES = ("wingman-controls", "wingman-flight")
MARKET_IDS = {"wingman-controls": MARKET_CONTROLS, "wingman-flight": MARKET_FLIGHT,
              "wingman-nav": MARKET_NAV}
# The Marketplace limits its listing to 300 characters. Keep this text separate
# from the reviewed module.json files, which the skill verifies byte for byte.
_LINKS = "https://www.wingman-ai.com and https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module"
LISTINGS = {
    "wingman-controls": (
        "Use SC Radio for music, Enhanced Timers for reminders and Wailing Wilma for ship alerts. "
        "Taps go to Wingman Navigation on this PC, never to the game. Get the Wingman AI voice "
        "assistant at https://www.wingman-ai.com and skills at "
        "https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module"
    ),
    "wingman-flight": (
        "Wingman Flight tells the Wingman AI voice assistant when you’re piloting. It shares seat, "
        "travel and flight status with Wingman Navigation on this PC. No game keys or actions. Get "
        + _LINKS
    ),
    "wingman-nav": (
        "Hear VerseGuide directions in Wingman AI and control overlay cards by voice. Requires "
        "VerseGuide Desktop, its VerseMFD add-on and Wingman Navigation on this PC. No game input. "
        + _LINKS
    ),
}
NAV_DESCRIPTION = (
    "Hear VerseGuide directions in Wingman AI and show or hide flight cards by voice. "
    "Confirm before clearing a route. No game keys. Requires VerseGuide Desktop, its VerseMFD "
    "add-on and the companion skill on this PC. Independent, not endorsed by ShipBit, VerseGuide "
    "or CIG. https://www.wingman-ai.com/ https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module"
)
CONTROL_PANELS = (
    "controls", "alerts", "stations", "radio", "volume", "presets",
    "timers", "wilma", "chatter", "watch", "audio",
)
MODULE_FILES = {
    "wingman-controls": ("module.json", "main.js", "icon.svg") + tuple(
        f"panels/{name}/panel.json" for name in CONTROL_PANELS
    ),
    "wingman-flight": ("module.json", "main.js", "icon.svg"),
    "wingman-nav": ("module.json", "main.js", "icon.svg"),
}
OLD_SPDX = b"// SPDX-License-Identifier: GPL-3.0-only"
NEW_SPDX = b"// SPDX-License-Identifier: MIT"


def _identity(author: str, year: int) -> None:
    if not isinstance(author, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", author):
        raise ValueError("Provide the verified Marketplace handle")
    if type(year) is not int or not 2000 <= year <= 9999:
        raise ValueError("Provide a four-digit copyright year")


def _panel_refs(value, local: str, published: str):
    """Rebind both displayed values and taps, preserving panel IDs and command names."""
    if isinstance(value, dict):
        return {
            k: published if k == "plugin" and v == local else _panel_refs(v, local, published)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_panel_refs(v, local, published) for v in value]
    if isinstance(value, str):
        return value.replace(f"plugins.{local}.", f"plugins.{published}.")
    return value


def module_files(module_id: str, author: str, year: int) -> dict[str, bytes]:
    """Return reviewed module-relative files. Navigation requires separate approval."""
    _identity(author, year)
    if module_id not in MODULE_FILES:
        raise ValueError("Unknown module")
    published = MARKET_IDS.get(module_id, module_id)
    root = SKILL / module_id
    files = {}
    for name in MODULE_FILES[module_id]:
        path = root / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Invalid source file: {name}")
        data = path.read_bytes()
        if name == "module.json" or name.endswith("/panel.json"):
            metadata = json.loads(data)
            if (metadata.get("author") != "Fowlplaychiken"
                    or metadata.get("license") != "GPL-3.0-only"
                    or name == "module.json" and metadata.get("id") != module_id):
                raise ValueError(f"Review source ownership: {name}")
            metadata.update(author=author, license="MIT")
            if name == "module.json":
                metadata["id"] = published
                if module_id == "wingman-nav":
                    metadata["description"] = NAV_DESCRIPTION
            else:
                metadata = _panel_refs(metadata, module_id, published)
            data = (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        elif name == "main.js":
            if not data.startswith(OLD_SPDX) or data.count(OLD_SPDX) != 1:
                raise ValueError("Review source SPDX header")
            data = NEW_SPDX + data[len(OLD_SPDX):]
        files[name] = data
    template = (ROOT / "ADDON-LICENSE.md").read_text(encoding="utf-8")
    files["LICENSE"] = template.format(author=author, year=year).encode("utf-8")
    return files


def verify_release(module_id: str, files: dict[str, bytes]) -> None:
    """Check the exact Marketplace release against what the installed skill accepts."""
    pins = {"wingman-controls": setup._MARKET_CONTROL_PINS,
            "wingman-flight": setup._MARKET_FLIGHT_PINS,
            "wingman-nav": setup._MARKET_NAV_PINS}.get(module_id)
    if pins is None or {name: sha256(data).hexdigest() for name, data in files.items()} != pins:
        raise ValueError(f"Review {module_id} files and runtime fingerprints before sharing")


def export(module_id: str, author: str, year: int, destination: Path, *, verify=False) -> Path:
    files = module_files(module_id, author, year)
    if verify:
        verify_release(module_id, files)
    metadata = json.loads(files["module.json"])
    published = metadata["id"]
    listing = LISTINGS[module_id]
    if len(listing) > 300:
        raise ValueError(f"Shorten the {module_id} Marketplace listing to 300 characters or fewer.")
    manifest = {
        "format": 1, "id": published, "kind": "module",
        "name": metadata["name"], "version": metadata["version"],
        "author": author, "license": "MIT", "app": "1.0.11",
        "description": listing,
    }
    archive_files = {f"modules/{published}/{name}": data for name, data in files.items()}
    archive_files["vmfd.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return _archive(destination / f"{published}-{metadata['version']}-MIT.vmfd", archive_files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", required=True, help="Verified Marketplace handle")
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", choices=tuple(MODULE_FILES),
                        help="Prepare one module for its own Marketplace entry")
    parser.add_argument("--verify", action="store_true",
                        help="Require exact skill fingerprints for the signed-off add-on")
    parser.add_argument("--include-nav", action="store_true",
                        help="Also export Navigation separately for VerseGuide access review")
    args = parser.parse_args()
    if args.only and args.include_nav:
        parser.error("--only and --include-nav cannot be combined")
    modules = (args.only,) if args.only else DEFAULT_MODULES + (("wingman-nav",) if args.include_nav else ())
    for module_id in modules:
        print(export(module_id, args.author, args.year, args.out, verify=args.verify))


if __name__ == "__main__":
    main()
