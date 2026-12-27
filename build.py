"""Build the Wingman skill and optional VerseMFD imports, including offline layouts."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import urllib.request
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from layout.crew import crew_templates
from layout.stations import station_files
from wingman_navigation.setup import MARKET_CONTROLS

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "wingman_navigation"
WHEEL = "websockets-16.1.1-py3-none-any.whl"
DIGEST = "6abbd3e82c731c8e531714466acd5d87b5e88ac3243465337ba71d68e23ae7e3"
URL = ("https://files.pythonhosted.org/packages/be/4d/"
       "2d0d67834092e354d2b0498f014a41249a89556bc406cf86f3e1557bb463/" + WHEEL)


def payload(wheel: bytes) -> dict[str, bytes]:
    if sha256(wheel).hexdigest() != DIGEST:
        raise ValueError("Wrong websockets wheel")
    files = {}
    for path in ("__init__.py", "default_config.yaml", "logo.png", "main.py", "navigation.py",
                 "transport.py", "local_voice.py", "orders.py", "setup.py", "direct.py",
                 "destinations.py", "tablet.py", "tablet_actions.py", "tablet_live.py", "starmap.py",
                 "events.py", "position.py", "flight.py", "director.py", "panel_reports.py",
                 "wingman-flight/main.js", "wingman-flight/icon.svg", "wingman-flight/module.json",
                 "wingman-controls/main.js", "wingman-controls/icon.svg", "wingman-controls/module.json",
                 "wingman-controls/panels/controls/panel.json", "wingman-controls/panels/alerts/panel.json",
                 "wingman-controls/panels/stations/panel.json",
                 "wingman-controls/panels/radio/panel.json", "wingman-controls/panels/volume/panel.json",
                 "wingman-controls/panels/presets/panel.json", "wingman-controls/panels/timers/panel.json",
                 "wingman-controls/panels/wilma/panel.json", "wingman-controls/panels/chatter/panel.json",
                 "wingman-controls/panels/watch/panel.json", "wingman-controls/panels/audio/panel.json",
                 "wingman-nav/main.js", "wingman-nav/module.json", "wingman-nav/icon.svg"):
        data = (SKILL / path).read_bytes()
        if path.endswith(".py"):
            compile(data, path, "exec")
        files[path] = data
    for path in ("LICENSE", "README.md", "docs/guide.md", "docs/course-check.svg",
                 "docs/navigation-link.svg", "docs/flight-deck.svg", "docs/crew-deck.svg",
                 "layout/README.md", "layout/crew-deck.md"):
        files[path] = (ROOT / path).read_bytes()
    files["dependencies/sc_panel_link_v1.py"] = (SKILL / "sc_panel_link_v1.py").read_bytes()
    files["wingman-controls/LICENSE"] = files["LICENSE"]
    files["wingman-flight/LICENSE"] = files["LICENSE"]
    with ZipFile(BytesIO(wheel)) as z:
        for item in z.infolist():
            path = PurePosixPath(item.filename)
            if item.is_dir():
                continue
            if (path.is_absolute() or ".." in path.parts or "\\" in item.filename
                    or path.parts[0] not in ("websockets", "websockets-16.1.1.dist-info")):
                raise ValueError("Invalid wheel member")
            files["dependencies/" + item.filename] = z.read(item)
    return files


def skill_version(config: bytes) -> str:
    versions = re.findall(rb"^version: ([0-9]+\.[0-9]+\.[0-9]+)\r?$", config, re.M)
    if len(versions) != 1:
        raise ValueError("Expected one Wingman Navigation version")
    return versions[0].decode("ascii")


def build(wheel: bytes, dest: Path) -> Path:
    source = payload(wheel)
    version = skill_version(source["default_config.yaml"])
    # Wingman loads custom main.py as a top-level file. Its dependency
    # directory stays on the import path only during this initial import.
    namespace = "wingman_navigation_v" + version.replace(".", "_")
    files = {
        (f"dependencies/{namespace}/{name}" if name.endswith(".py")
         and not name.startswith("dependencies/") or name.startswith(("wingman-nav/", "wingman-controls/", "wingman-flight/"))
         else name): data
        for name, data in source.items()
    }
    files["main.py"] = (
        "import importlib\n\nimportlib.invalidate_caches()\n"
        f'WingmanNavigation = importlib.import_module("{namespace}.main").WingmanNavigation\n'
    ).encode("ascii")
    return _archive(dest / f"wingman_navigation-{version}.zip", {
        SKILL.name + "/" + name: data for name, data in files.items()
    })


def _archive(path: Path, files: dict[str, bytes]) -> Path:
    path.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(path, "x") as z:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as z:
        if z.testzip() or any(z.read(k) != v for k, v in files.items()):
            raise ValueError("Release verification failed")
    return path


def build_display(wheel: bytes, dest: Path, *, templates_only: bool = False) -> Path:
    """Keep supplier artwork and panels as dependencies in either native import."""
    data = (ROOT / "layout" / "flight-deck.json").read_bytes()
    display = json.loads(data)
    files = {"mfds/flight-deck.json": data, **station_files()}
    if (display["format"] != 1 or display["kind"] != "versemfd-mfd"
            or display["mfd"]["name"] != "Flight Deck"):
        raise ValueError("Invalid display")
    manifest = {
        "format": 1, "id": "flight-deck", "kind": "mfd", "app": "1.0.11",
        "name": display["name"], "version": "0.1.6", "author": display["author"],
        "description": display["description"], "license": display["license"],
        "needs": [
            {"kind": "module", "id": "verseguide", "version": "0.3.7"},
            {"kind": "module", "id": "fleetyards", "version": "0.2.4"},
            {"kind": "theme", "id": display["mfd"]["look"]["theme"]},
        ],
    }
    if templates_only:
        manifest.update(
            id="flight-deck-layouts", name="Flight Deck Layouts",
            description="Four display templates for an existing Wingman Controls installation.",
        )
        manifest["needs"].append({"kind": "module", "id": MARKET_CONTROLS, "version": "0.1.4"})
        filename = "Flight-Deck-Layouts.vmfd"
    else:
        files.update({"modules/" + key: value for key, value in payload(wheel).items()
                      if key.startswith(("wingman-controls/", "wingman-flight/"))})
        filename = "Flight-Deck.vmfd"
    files["vmfd.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    return _archive(dest / filename, files)


def build_crew(dest: Path, *, marketplace: bool = False) -> Path:
    """Package only display layouts for installed modules from the same channel."""
    displays = crew_templates()
    base = displays["crew-deck"]
    manifest = {
        "format": 1, "kind": "mfd", "app": "1.0.12",
        "id": "crew-deck-market" if marketplace else "crew-deck",
        "version": "0.1.1", "author": base["author"], "license": base["license"],
        "name": "Crew Deck", "description": "Four optional Flight Deck layouts with Voice Comms.",
        "needs": [
            {"kind": "module", "id": "verseguide", "version": "0.3.7"},
            {"kind": "module", "id": "fleetyards", "version": "0.2.4"},
            {"kind": "theme", "id": base["mfd"]["look"]["theme"]},
            {"kind": "module", "id": MARKET_CONTROLS if marketplace else "wingman-controls",
             "version": "0.1.4"},
            {"kind": "module", "id": "voice-comms-4x81p" if marketplace else "voice-comms",
             "version": "0.1.0"},
        ],
    }
    contents = {"vmfd.json": manifest, **{f"mfds/{key}.json": data for key, data in displays.items()}}
    name = "Crew-Deck-Marketplace.vmfd" if marketplace else "Crew-Deck.vmfd"
    return _archive(dest / name, {
        path: (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        for path, obj in contents.items()
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--crew", action="store_true", help="Build only the two Voice Comms layout files")
    args = parser.parse_args()
    if args.crew:
        for market in (False, True):
            archive = build_crew(args.out, marketplace=market)
            print(sha256(archive.read_bytes()).hexdigest(), archive.name)
        raise SystemExit(0)
    if args.wheel:
        wheel = args.wheel.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=15) as response:
            if response.geturl() != URL:
                raise ValueError("Unexpected dependency redirect")
            wheel = response.read(500_000)
    package = build(wheel, args.out)
    print(sha256(package.read_bytes()).hexdigest(), package.name)
    display = build_display(wheel, args.out)
    print(sha256(display.read_bytes()).hexdigest(), display.name)
    layouts = build_display(wheel, args.out, templates_only=True)
    print(sha256(layouts.read_bytes()).hexdigest(), layouts.name)
