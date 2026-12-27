import json
import hashlib
import os
import re
from zipfile import ZipFile

import pytest

import marketplace
from wingman_navigation import setup, transport


@pytest.mark.parametrize("module_id", marketplace.MODULE_FILES)
def test_copy_preserves_source_except_license_author_and_identity(module_id):
    files = marketplace.module_files(module_id, "reviewed-handle", 2026)
    assert set(files) == set(marketplace.MODULE_FILES[module_id]) | {"LICENSE"}
    assert b"Copyright (c) 2026 reviewed-handle" in files["LICENSE"]
    assert b"Permission is hereby granted" in files["LICENSE"]
    for name, data in files.items():
        if name == "LICENSE":
            continue
        original = (marketplace.SKILL / module_id / name).read_bytes()
        if name == "module.json" or name.endswith("/panel.json"):
            expected = json.loads(original)
            expected.update(author="reviewed-handle", license="MIT")
            identity = marketplace.MARKET_IDS.get(module_id, module_id)
            if name == "module.json":
                expected["id"] = identity
                if module_id == "wingman-nav":
                    expected["description"] = marketplace.NAV_DESCRIPTION
                    assert "https://www.wingman-ai.com/" in expected["description"]
                    assert "No game keys" in expected["description"]
            else:
                expected = json.loads(json.dumps(expected)
                                      .replace(f"plugins.{module_id}.", f"plugins.{identity}.")
                                      .replace(f'"plugin": "{module_id}"', f'"plugin": "{identity}"'))
            assert json.loads(data) == expected
        elif name == "main.js":
            assert data == original.replace(marketplace.OLD_SPDX, marketplace.NEW_SPDX, 1)
        else:
            assert data == original


@pytest.mark.parametrize("module_id", marketplace.MODULE_FILES)
def test_archive_is_single_module_and_reproducible(module_id, tmp_path):
    first = marketplace.export(module_id, "reviewed-handle", 2026, tmp_path / "a")
    second = marketplace.export(module_id, "reviewed-handle", 2026, tmp_path / "b")
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as archive:
        manifest = json.loads(archive.read("vmfd.json"))
        assert manifest["kind"] == "module"
        identity = marketplace.MARKET_IDS.get(module_id, module_id)
        assert manifest["id"] == identity
        assert manifest["author"] == "reviewed-handle"
        assert manifest["license"] == "MIT"
        description = manifest["description"]
        assert len(description) <= 300
        assert "https://www.wingman-ai.com" in description
        assert "START HERE.html" in description
        assert "No game input." in description
        assert marketplace.SETUP_URL in description.split()
        assert re.fullmatch(
            r"https://github\.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/latest/"
            r"download/VerseMFD-Wingman-Setup\.zip", marketplace.SETUP_URL)
        for page in ("README.md", "docs/guide.md", "layout/README.md"):
            assert marketplace.SETUP_URL in (marketplace.ROOT / page).read_text(encoding="utf-8")
        expected = {f"modules/{identity}/{name}": data for name, data in
                    marketplace.module_files(module_id, "reviewed-handle", 2026).items()}
        assert set(archive.namelist()) == set(expected) | {"vmfd.json"}
        assert all(archive.read(name) == data for name, data in expected.items())
    with pytest.raises(FileExistsError):
        marketplace.export(module_id, "reviewed-handle", 2026, tmp_path / "a")


def test_overlong_listing_is_rejected_before_writing(tmp_path, monkeypatch):
    monkeypatch.setitem(marketplace.LISTINGS, "wingman-nav", "x" * 301)
    with pytest.raises(ValueError, match="300"):
        marketplace.export("wingman-nav", "reviewed-handle", 2026, tmp_path)
    assert not list(tmp_path.iterdir())


def test_default_excludes_navigation():
    assert marketplace.DEFAULT_MODULES == ("wingman-controls", "wingman-flight")


@pytest.mark.parametrize("author,year", [("", 2026), ("../name", 2026),
                                         ("name\nother", 2026), ("name", 0),
                                         ("name", True)])
def test_invalid_identity_rejected(author, year):
    with pytest.raises(ValueError):
        marketplace.module_files("wingman-controls", author, year)


def test_unknown_module_rejected():
    with pytest.raises(ValueError):
        marketplace.module_files("../wingman-controls", "reviewed-handle", 2026)


def test_every_display_binding_and_button_uses_the_reviewed_peer():
    module = setup.MARKET_CONTROLS
    files = marketplace.module_files("wingman-controls", "reviewed-handle", 2026)
    definitions = {v["path"] for v in json.loads(files["module.json"])["values"]}
    def taps(group):
        for widget in group.get("widgets", []):
            yield from widget.get("tap", [])
            yield from taps(widget)

    commands = set()
    paths = set()
    nested = False
    for name, data in files.items():
        if not name.endswith("/panel.json"):
            continue
        panel = json.loads(data)
        original = json.loads((marketplace.SKILL / "wingman-controls" / name).read_bytes())
        assert panel["id"] == original["id"]
        for plugin, variable in re.findall(r"plugins\.([\w-]+)\.([\w.]+)", data.decode()):
            assert plugin == module and variable in definitions
            paths.add(variable)
        reviewed = list(taps(panel))
        assert [tap["command"] for tap in reviewed] == [tap["command"] for tap in taps(original)]
        nested |= len(reviewed) > sum(len(widget.get("tap", [])) for widget in panel["widgets"])
        for tap in reviewed:
            assert tap["plugin"] == module
            commands.add(tap["command"])
    assert nested, "Include buttons inside the compact panels' frames"
    assert {"wilma_status", "station_tune", "level_40", "timer_5"} <= commands
    assert "state.wilma" in paths


@pytest.mark.parametrize("source", marketplace.MODULE_FILES)
def test_marketplace_release_refuses_an_unknown_publisher(source, tmp_path):
    pins = {"wingman-controls": setup._MARKET_CONTROL_PINS,
            "wingman-flight": setup._MARKET_FLIGHT_PINS,
            "wingman-nav": setup._MARKET_NAV_PINS}[source]
    identity = marketplace.MARKET_IDS[source]
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]{0,56}-[0123456789abcdefghjkmnpqrstvwxyz]{5}", identity)
    assert any(c.isdigit() for c in identity[-5:])
    files = marketplace.module_files(source, "reviewed-handle", 2026)
    assert json.loads(files["module.json"])["id"] == identity
    assert set(files) == set(pins)
    for name in ("main.js", "icon.svg"):
        assert hashlib.sha256(files[name]).hexdigest() == pins[name]
    with pytest.raises(ValueError, match="runtime fingerprints"):
        marketplace.export(source, "reviewed-handle", 2026, tmp_path, verify=True)
    assert not list(tmp_path.iterdir())
    assert transport._APPS[identity] == transport._APPS[source]
    assert source + "-extra" not in transport._APPS


@pytest.mark.skipif(os.name != "nt", reason="Windows Store filesystem checks")
@pytest.mark.parametrize("source", marketplace.DEFAULT_MODULES)
def test_marketed_module_never_stages_a_second_copy(tmp_path, monkeypatch, source):
    modules = tmp_path / "modules"
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda _: "1.0.12.0")
    published = marketplace.MARKET_IDS[source]
    folder = modules / published
    flight = source == "wingman-flight"
    install = setup.install_flight if flight else setup.install_controls
    selected = setup.flight_module if flight else setup.control_installation
    example = marketplace.module_files(source, "reviewed-handle", 2026)
    key = "_MARKET_FLIGHT_PINS" if flight else "_MARKET_CONTROL_PINS"
    monkeypatch.setattr(setup, key, {k: hashlib.sha256(v).hexdigest() for k, v in example.items()})
    artifact = marketplace.export(source, "reviewed-handle", 2026, tmp_path, verify=True)
    with ZipFile(artifact) as z:
        z.extractall(tmp_path)
    assert selected() == (published if flight else setup.InstalledModule(published, "0.1.5"))
    assert "is installed" in install()
    assert not (modules / source).exists()
    (modules / source).mkdir()
    assert not selected() and "two copies" in install()
    (modules / source).rmdir()
    (folder / "main.js").write_bytes(b"changed")
    assert not selected() and "left it alone" in install()
    assert not (modules / source).exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows Store filesystem checks")
def test_navigation_uses_only_the_verified_installation(tmp_path, monkeypatch):
    modules = tmp_path / "modules"
    identity = setup.MARKET_NAV
    monkeypatch.setattr(setup, "_modules_directory", lambda: modules)
    monkeypatch.setattr(setup, "app_version", lambda _: "1.0.13.0")
    files = marketplace.module_files("wingman-nav", "reviewed-handle", 2026)
    monkeypatch.setattr(setup, "_MARKET_NAV_PINS", {
        name: hashlib.sha256(data).hexdigest() for name, data in files.items()
    })
    package = marketplace.export("wingman-nav", "reviewed-handle", 2026, tmp_path, verify=True)
    assert not setup.navigation_module()
    with ZipFile(package) as archive:
        archive.extractall(tmp_path)
    assert setup.navigation_module() == identity
    receipt = modules / identity / "vg-exempt.json"
    receipt.write_bytes(b"opaque, validated by VerseMFD alone")
    assert setup.navigation_module() == identity
    assert setup.setup_status() == setup.READY_TO_PAIR
    assert "is installed" in setup.install_bridge()
    assert "Use the VerseMFD Marketplace for updates" in setup.install_bridge(update=True)
    local = modules / "wingman-nav"
    local.mkdir()
    assert setup.install_bridge() == setup.setup_status()
    assert "Two Wingman" in setup.install_bridge(update=True)
    assert not setup.navigation_module()
    local.rmdir()
    assert not (modules / "wingman-nav").exists()
    monkeypatch.setattr(setup, "app_version", lambda _: "1.0.11.0")
    assert "Keep only one" in setup.install_bridge()
    assert not (modules / "wingman-nav").exists()
    local.mkdir()
    assert "Two Wingman" in setup.setup_status()
    assert not setup.navigation_module()
    local.rmdir()
    (modules / identity / "main.js").write_bytes(b"changed")
    assert not setup.navigation_module()
    assert "Review the existing" in setup.setup_status()
    assert receipt.read_bytes() == b"opaque, validated by VerseMFD alone"
