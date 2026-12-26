"""Exercise installer decisions without running WinGet, Store, or any app."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from wingman_navigation import setup


ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {"guide": "2.0.9.0", "mfd": "1.0.11.0"}


def test_full_package_name_rejects_shadow_publisher_and_resource():
    family = "VerseGuide.VerseMFD_3xejh9t981ba0"
    exact = "VerseGuide.VerseMFD_1.0.11.0_x64__3xejh9t981ba0"
    assert setup._package_version(exact, family) == (1, 0, 11, 0)
    assert setup._package_version(exact.replace("VerseMFD", "VerseMFD.Custom"), family) is None
    assert setup._package_version(exact.replace("3xejh9t981ba0", "zzzzzzzzzzzzz"), family) is None
    assert setup._package_version(exact.replace("x64__", "x64_en-us_"), family) is None


def test_app_version_uses_only_store_registration(monkeypatch):
    registered = Mock(return_value=[((2, 0, 9, 0), "package")])
    monkeypatch.setattr(setup, "_registered_packages", registered)
    assert setup.app_version("guide") == "2.0.9.0"
    assert setup.app_version("fake") is None
    registered.assert_called_once_with("VerseGuide.VerseGuideDesktop_3xejh9t981ba0", (3,))


@pytest.fixture
def store(monkeypatch, tmp_path):
    registered = Mock(return_value=None)
    executable = tmp_path / "WindowsApps" / "winget.exe"
    source = Mock(return_value=True)
    run = Mock(return_value=subprocess.CompletedProcess([], 0))
    open_store = Mock()
    monkeypatch.setattr(setup, "_verified_version", registered)
    monkeypatch.setattr(setup, "_winget_executable", lambda: executable)
    monkeypatch.setattr(setup, "_official_store_source", source)
    monkeypatch.setattr(setup, "_winget", run)
    monkeypatch.setattr(setup.os, "startfile", open_store)
    return registered, executable, source, run, open_store


def test_install_app_verifies_registration_after_exact_silent_install(store):
    registered, executable, source, run, open_store = store
    registered.side_effect = [None, "1.0.11.0"]
    assert setup.install_app("mfd") == "VerseMFD 1.0.11.0 is installed."
    source.assert_called_once_with(executable)
    run.assert_called_once_with(executable, [
        "install", "--exact", "--id", "9NM4M4D0R6M6", "--source", "msstore",
        "--silent", "--disable-interactivity", "--no-upgrade",
    ], 120)
    open_store.assert_not_called()


def test_already_installed_skips_winget_and_store(store):
    registered, _, source, run, open_store = store
    registered.return_value = "2.0.9.0"
    assert setup.install_app("guide") == "VerseGuide Desktop 2.0.9.0 is already installed."
    source.assert_not_called()
    run.assert_not_called()
    open_store.assert_not_called()


@pytest.mark.parametrize("returncode", (0x8A150041, -1978335162))
def test_terms_open_the_specific_store_product_without_autoacceptance(store, returncode):
    _, _, _, run, open_store = store
    run.return_value.returncode = returncode
    assert "review any terms" in setup.install_app("guide").lower()
    open_store.assert_called_once_with("ms-windows-store://pdp/?ProductId=9PNN60CC01N4")
    assert run.call_count == 1


def test_untrusted_source_skips_winget_install(store):
    _, _, source, run, open_store = store
    source.return_value = False
    setup.install_app("mfd")
    run.assert_not_called()
    open_store.assert_called_once_with("ms-windows-store://pdp/?ProductId=9NM4M4D0R6M6")


@pytest.mark.parametrize("timed_out", (False, True))
def test_unverified_install_is_not_retried_or_called_success(store, timed_out):
    _, _, _, run, open_store = store
    if timed_out:
        run.side_effect = subprocess.TimeoutExpired("winget", 120)
    assert "could not verify" in setup.install_app("mfd")
    assert run.call_count == 1
    open_store.assert_not_called()


def test_win_get_options_do_not_use_shell_or_console(monkeypatch, tmp_path):
    run = Mock(return_value=subprocess.CompletedProcess([], 0, b"{}"))
    monkeypatch.setattr(setup.subprocess, "run", run)
    executable = tmp_path / "winget.exe"
    assert not setup._official_store_source(executable)
    args, options = run.call_args
    assert args[0] == [
        str(executable), "source", "export", "--name", "msstore", "--disable-interactivity"
    ]
    assert options["shell"] is False
    assert options["creationflags"] == subprocess.CREATE_NO_WINDOW
    assert options["timeout"] == 10

    run.return_value.stdout = (
        b'{"Name":"msstore","Type":"Microsoft.Rest","Identifier":"StoreEdgeFD",'
        b'"Arg":"https://storeedgefd.dsx.mp.microsoft.com/v9.0"}'
    )
    assert setup._official_store_source(executable)


def test_start_navigation_opens_only_the_two_registered_apps(monkeypatch):
    monkeypatch.setattr(setup, "app_version", VERSIONS.get)
    activated = []
    monkeypatch.setattr(setup, "_activate", activated.append)
    assert setup.open_navigation(lambda: True).startswith("Opened VerseGuide Desktop and VerseMFD")
    assert activated == [
        "VerseGuide.VerseGuideDesktop_3xejh9t981ba0!VerseGuideDesktop",
        "VerseGuide.VerseMFD_3xejh9t981ba0!VerseMFD",
    ]
    activated.clear()
    assert "interrupted" in setup.open_navigation(lambda: not activated)
    assert len(activated) == 1
    activated.clear()
    monkeypatch.setattr(setup, "app_version", {"guide": VERSIONS["guide"]}.get)
    assert setup.open_navigation(lambda: True).startswith("Install VerseMFD")
    assert not activated


def test_start_navigation_reports_partial_launch_and_stops(monkeypatch):
    monkeypatch.setattr(setup, "app_version", VERSIONS.get)
    activate = Mock(side_effect=[None, OSError("private detail")])
    monkeypatch.setattr(setup, "_activate", activate)
    assert setup.open_navigation(lambda: True) == "Windows couldn't open VerseMFD. Open it from Start."
    assert activate.call_count == 2


def test_open_app_uses_only_fixed_registered_aumid(monkeypatch):
    monkeypatch.setattr(setup, "app_version", VERSIONS.get)
    activate = Mock()
    monkeypatch.setattr(setup, "_activate", activate)
    assert "Connect screen" in setup.open_app("guide")
    activate.assert_called_once_with("VerseGuide.VerseGuideDesktop_3xejh9t981ba0!VerseGuideDesktop")
    assert setup.open_app("some other app") == "Choose VerseGuide Desktop or VerseMFD."


@pytest.fixture
def stage(monkeypatch, tmp_path):
    bundle = tmp_path / "supplier" / "wingman-nav"
    packaged = ROOT / "wingman_navigation" / "wingman-nav"
    shutil.copytree(packaged, bundle)
    app_data = tmp_path / "app-data"
    local_state = (
        app_data / "Packages" / "VerseGuide.VerseMFD_3xejh9t981ba0" / "LocalState"
    )
    local_state.mkdir(parents=True)
    monkeypatch.setattr(setup, "_BUNDLE", bundle)
    monkeypatch.setattr(setup, "_local_app_data", lambda: app_data)
    monkeypatch.setattr(setup, "app_version", VERSIONS.get)
    return bundle, local_state / "modules"


def test_bridge_stages_exact_bundle_and_leaves_other_add_ons(stage):
    bundle, modules = stage
    modules.mkdir()
    (modules / "other-addon").mkdir()
    assert "Ask to install Wingman Navigation" in setup.setup_status()
    assert "review Wingman Navigation's permissions" in setup.install_bridge()
    installed = modules / "wingman-nav"
    for source in bundle.iterdir():
        assert (installed / source.name).read_bytes() == source.read_bytes()
    assert {entry.name for entry in modules.iterdir()} == {"wingman-nav", "other-addon"}
    assert {entry.name for entry in modules.parent.iterdir()} == {"modules"}
    assert "already staged" in setup.install_bridge()
    assert "ready for pairing" in setup.setup_status()


@pytest.mark.parametrize("fail", [False, True])
def test_upgrade_retains_prior_version_outside_modules_and_rolls_back_on_failure(stage, monkeypatch, fail):
    bundle, modules = stage
    installed = modules / "wingman-nav"
    backup = modules.parent / "wingman-nav-backup-0.1.0"
    shutil.copytree(bundle, installed)
    old = installed / "main.js"
    old.write_bytes(b"// previous test version")
    monkeypatch.setattr(setup, "_PREVIOUS_SHA256", {
        **setup._BUNDLE_SHA256, "main.js": hashlib.sha256(old.read_bytes()).hexdigest()})
    assert "update the navigation bridge" in setup.setup_status()
    assert "update the navigation bridge" in setup.install_bridge()
    assert not backup.exists()
    if fail:
        monkeypatch.setattr(setup, "_stage_new_bridge", Mock(side_effect=OSError()))
        assert "restored" in setup.install_bridge(update=True)
        assert setup._previous_bridge(installed) and not backup.exists()
    else:
        assert "bridge updated" in setup.install_bridge(update=True)
        assert setup._previous_bridge(backup)
        assert setup._verified_bundle(installed) == setup._verified_bundle(bundle)
        assert "already staged" in setup.install_bridge(update=True)
    assert list(modules.iterdir()) == [installed]


def test_compatible_local_bridge_does_not_need_an_update_to_pair(stage, monkeypatch):
    bundle, modules = stage
    installed = modules / "wingman-nav"
    shutil.copytree(bundle, installed)
    manifest = installed / "module.json"
    manifest.write_bytes(manifest.read_bytes().replace(b'"0.1.2"', b'"0.1.1"'))
    monkeypatch.setattr(setup, "_LOCAL_011_SHA256", {
        **setup._BUNDLE_SHA256, "module.json": hashlib.sha256(manifest.read_bytes()).hexdigest()})
    assert setup.setup_status() == setup.READY_TO_PAIR
    assert setup.navigation_module() == "wingman-nav"
    assert setup.install_bridge() == setup._UPDATE
    assert "bridge updated" in setup.install_bridge(update=True)
    assert setup._previous_bridge(modules.parent / "wingman-nav-backup-0.1.1") == "0.1.1"
    assert manifest.read_bytes() == (bundle / "module.json").read_bytes()


@pytest.mark.parametrize("version", ["1.0.12.0", "1.0.100.0", "2.0.0.0"])
def test_marketplace_install_is_never_replaced_or_silently_granted(stage, monkeypatch, version):
    bundle, modules = stage
    monkeypatch.setattr(setup, "app_version", {**VERSIONS, "mfd": version}.get)
    status = setup.setup_status()
    result = setup.install_bridge()
    assert "listed in the VerseMFD Marketplace" in status
    assert "Open the Wingman Navigation listing" in status
    assert "does not grant access" in status
    assert "listed in the VerseMFD Marketplace" in result
    assert "does not grant access" in result
    assert not modules.exists()
    installed = modules / "wingman-nav"
    shutil.copytree(bundle, installed)
    receipt = installed / "vg-exempt.json"
    receipt.write_bytes(b"opaque; only the vendor checks access")
    assert setup.setup_status() == setup.READY_TO_PAIR
    assert setup.navigation_module() == "wingman-nav"
    assert "local copy" in setup.install_bridge()
    assert "Marketplace" in setup.install_bridge(update=True)
    assert receipt.read_bytes() == b"opaque; only the vendor checks access"
    with pytest.raises(ValueError):
        setup._verified_bundle(installed)
    (installed / "main.js").write_bytes(b"// changed")
    assert "Review the existing" in setup.setup_status()


def test_bridge_does_not_replace_existing_different_or_partial_files(stage):
    _, modules = stage
    existing = modules / "wingman-nav"
    existing.mkdir(parents=True)
    private = existing / "module.json"
    private.write_text('{"id":"different"}', encoding="utf-8")
    assert "existing Wingman Navigation module differs" in setup.install_bridge()
    assert "existing Wingman Navigation module differs" in setup.install_bridge(update=True)
    assert private.read_text(encoding="utf-8") == '{"id":"different"}'
    assert {entry.name for entry in existing.iterdir()} == {"module.json"}


def test_bridge_rejects_tampering_before_touching_destination(stage):
    bundle, modules = stage
    (bundle / "main.js").write_text("unexpected", encoding="utf-8")
    assert "could not be verified" in setup.install_bridge()
    assert not modules.exists()


def test_bridge_rejects_reparse_points_without_entering_them(stage, monkeypatch):
    _, modules = stage
    modules.mkdir()
    initial_lstat = Path.lstat
    reparse = Mock(st_mode=0, st_file_attributes=setup.stat.FILE_ATTRIBUTE_REPARSE_POINT)

    def lstat(path):
        return reparse if path == modules else initial_lstat(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    assert "could not verify the VerseMFD add-ons folder" in setup.install_bridge()
    assert not list(modules.iterdir())


@pytest.fixture
def guide_settings(monkeypatch, tmp_path):
    path = (
        tmp_path / "Packages" / "VerseGuide.VerseGuideDesktop_3xejh9t981ba0"
        / "LocalState" / "settings.json"
    )
    path.parent.mkdir(parents=True)
    monkeypatch.setattr(setup, "_local_app_data", lambda: tmp_path)
    monkeypatch.setattr(setup, "app_version", VERSIONS.get)
    return path


@pytest.mark.parametrize(("cards", "expected"), [
    ([{"card": "planetary-radar", "on": False}, {"card": "other"}], "extra1"),
    ([{}, {"card": "planetary-radar", "on": True}], "extra2"),
    ([{"card": "planetary-radar"}, {"card": "planetary-radar", "on": False}], None),
    ([{"card": "planetary-radar", "on": False}, {"card": "planetary-radar", "on": True}], "extra2"),
    ([{"card": "planetary-radar", "on": True}, {"card": "planetary-radar", "on": False}], "extra1"),
    ([{"card": "planetary-radar", "on": True}, {"card": "planetary-radar", "on": True}], None),
    ([{"card": "planetary-radar", "on": 1}, {"card": "planetary-radar", "on": False}], None),
    ([{"card": "Planetary-Radar"}, {"card": "other"}], None),
    ([{"card": "planetary-radar"}], None),
    ([{"card": "planetary-radar"}, {"card": True}], None),
    ([{"card": "planetary-radar"}, None], None),
])
def test_radar_slot_matches_only_one_exact_card(guide_settings, cards, expected):
    guide_settings.write_text(json.dumps({"extra_overlays": cards}), encoding="utf-8")
    assert setup.radar_slot() == expected


@pytest.mark.parametrize("index", [0, 1])
def test_radar_setup_reports_the_specific_disabled_slot(guide_settings, index):
    extras = [{}, {}]
    extras[index] = {"card": "planetary-radar", "on": False}
    guide_settings.write_text(json.dumps({"extra_overlays": extras}), encoding="utf-8")
    slot = f"extra{index + 1}"
    assert setup.radar_setup("auto") == (
        slot, f"In VerseGuide Desktop settings, open Extra overlay {index + 1} and select Planetary Radar under Card."
    )
    assert "select your radar under Card" in setup.radar_setup(slot)[1]
    assert setup.radar_setup("unassigned")[0] is None
    extras[index]["on"] = True
    guide_settings.write_text(json.dumps({"extra_overlays": extras}), encoding="utf-8")
    assert setup.radar_setup("auto") == (slot, "")
    assert setup.radar_setup(slot) == (slot, "")


@pytest.mark.parametrize(("value", "expected"), [
    (True, True), (False, False), ("true", None), (1, None), (None, None),
])
def test_local_api_status_reports_only_a_boolean(guide_settings, value, expected):
    guide_settings.write_text(json.dumps({"local_api": value}), encoding="utf-8")
    assert setup.local_api_status() is expected


def test_guide_settings_fail_closed_on_missing_invalid_or_oversized_data(guide_settings, monkeypatch):
    monkeypatch.setattr(setup, "_MAX_GUIDE_SETTINGS_BYTES", 64)
    for data in (None, b"[", b"[]", b'{"local_api":true}' + b" " * 64):
        if data is not None:
            guide_settings.write_bytes(data)
        assert setup.radar_slot() is None
        assert setup.local_api_status() is None


def test_guide_settings_reject_duplicate_keys(guide_settings):
    guide_settings.write_bytes(b'{"local_api":false,"local_api":true}')
    assert setup.local_api_status() is None
    guide_settings.write_bytes(b'{"extra_overlays":[{"card":"other","card":"planetary-radar"},{}]}')
    assert setup.radar_slot() is None


@pytest.mark.parametrize("kind", ("file", "parent"))
def test_guide_settings_reject_reparse_points(guide_settings, monkeypatch, kind):
    guide_settings.write_bytes(b'{"local_api":true}')
    reparse_path = guide_settings if kind == "file" else guide_settings.parent
    initial_lstat = Path.lstat
    reparse = Mock(st_mode=0, st_file_attributes=setup.stat.FILE_ATTRIBUTE_REPARSE_POINT)

    def lstat(path):
        return reparse if path == reparse_path else initial_lstat(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    assert setup.radar_slot() is None
    assert setup.local_api_status() is None


def test_guide_settings_require_store_registration(monkeypatch):
    monkeypatch.setattr(setup, "app_version", lambda app: None)
    read_path = Mock(side_effect=AssertionError("Settings file should not be located"))
    monkeypatch.setattr(setup, "_local_app_data", read_path)
    assert setup.radar_slot() is None
    assert setup.local_api_status() is None
    read_path.assert_not_called()
