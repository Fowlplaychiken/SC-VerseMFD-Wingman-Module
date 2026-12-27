"""Release checks use the real reviewed skill archives when a cache is supplied."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest

import build
import kit


def _archive(filename):
    body = BytesIO()
    with ZipFile(body, "w") as z:
        z.writestr(filename, "never install")
    return body.getvalue()


@pytest.mark.parametrize("filename", [
    "other/default_config.yaml", "sc_radio/../outside", "sc_radio/\\redirect",
    "sc_radio/extra:stream", "sc_radio//extra", "sc_radio/hidden./file",
])
def test_never_expand_foreign_or_ambiguous_members(filename):
    with pytest.raises(ValueError, match="skill path"):
        kit.contents(_archive(filename), "sc_radio", "ScRadio")


def test_required_skills_cannot_be_silently_dropped_or_replaced(tmp_path):
    specs = json.loads(kit.LOCK.read_bytes())
    assert {k: item["id"] for k, item in specs.items()} == kit.SKILLS
    partial = {k: b"" for k in kit.SKILLS if k != "enhanced_timers"}
    with pytest.raises(ValueError, match="required"):
        kit.assemble(partial, specs)
    (tmp_path / f"sc_radio-{specs['sc_radio']['version']}.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        kit._pinned("sc_radio", specs["sc_radio"], tmp_path)


@pytest.fixture
def kit_folder(tmp_path):
    cache = os.environ.get("WINGMAN_KIT_CACHE")
    if not cache:
        pytest.skip("Set WINGMAN_KIT_CACHE to the release input folder for offline distribution checks")
    cache = Path(cache)
    wheel = (cache / build.WHEEL).read_bytes()
    first = kit.bundle(wheel, tmp_path / "a", cache)
    second = kit.bundle(wheel, tmp_path / "b", cache)
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as package:
        assert package.testzip() is None
        package.extractall(tmp_path / "installer")
    return tmp_path / "installer"


def test_one_zip_includes_the_two_import_paths_and_four_unique_skills(kit_folder):
    root = kit_folder / "custom_skills"
    assert {p.name for p in root.iterdir()} == set(kit.SKILLS)
    assert not list(root.rglob("*.zip"))
    records = json.loads((kit_folder / "skills.json").read_bytes())
    assert len(records) == len({r["id"] for r in records}) == 4
    for record in records:
        folder = root / record["folder"]
        tree = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        assert kit.fingerprint(tree) == record["fingerprint"]
        assert {"main.py", "default_config.yaml", "LICENSE"} <= tree.keys()
    assert (root / "sc_radio/dependencies/winrt/_winrt.cp311-win_amd64.pyd").is_file()
    assert (root / "wingman_navigation/docs/flight-deck.svg").is_file()
    assert b"Install Skills.ps1" in (kit_folder / "START HERE.html").read_bytes()
    for layouts in (True, False):
        filename = "Flight-Deck-Layouts.vmfd" if layouts else "Flight-Deck.vmfd"
        with ZipFile(kit_folder / "Displays" / filename) as z:
            assert z.testzip() is None
            assert not any(n.endswith((".py", ".pyd", ".ps1")) for n in z.namelist())
            modules = {n.split("/")[1] for n in z.namelist() if n.startswith("modules/")}
            assert modules == (set() if layouts else {"wingman-controls", "wingman-flight"})


@pytest.mark.skipif(os.name != "nt", reason="Uses Windows PowerShell")
def test_install_repeat_upgrade_and_private_skill_preservation(kit_folder, tmp_path):
    def run(*extra, success=True):
        result = subprocess.run([
            "powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(kit_folder / "Install Skills.ps1"),
            "-Quiet", *extra,
        ], env={**os.environ, "APPDATA": str(user)}, capture_output=True, timeout=60,
           creationflags=subprocess.CREATE_NO_WINDOW)
        assert (result.returncode == 0) == success
        return result.stdout

    user = tmp_path / "example profile"
    parent = user / "ShipBit/WingmanAI"
    parent.mkdir(parents=True)
    skills = parent / "custom_skills"
    (parent / "settings.yaml").write_text("saved", encoding="utf-8")
    assert run("-CheckOnly").count(b"Would install") == 4
    assert not skills.exists()
    assert run().count(b"Installed  ") == 4
    assert run().count(b"Already installed") == 4

    # Use a real prior release if supplied. Never read the user's installations.
    cache = Path(os.environ["WINGMAN_KIT_CACHE"])
    old = cache / "sc_radio-0.2.10.zip"
    if old.exists():
        assert sha256(old.read_bytes()).hexdigest() == "5972e46841023b3f7b4081e5e2042e71f0b30f4c20ea3cccb5069ec42716019a"
        (skills / "sc_radio").rename(tmp_path / "current")
        with ZipFile(old) as package:
            package.extractall(skills)
    private = skills / "wailing_wilma/custom.txt"
    private.write_bytes(b"keep")
    (skills / "enhanced_timers").rename(skills / "other_name")
    outcome = run()
    assert b"Kept existing wailing_wilma" in outcome and b"Skipped enhanced_timers" in outcome
    assert not (skills / "enhanced_timers").exists()
    assert private.read_bytes() == b"keep" and (parent / "settings.yaml").read_bytes() == b"saved"
    if old.exists():
        backup, = parent.glob("Skill setup */sc_radio.previous/default_config.yaml")
        assert b"0.2.10" in backup.read_bytes()
        assert b"Installed  sc_radio" in outcome
    (kit_folder / "custom_skills/wingman_navigation/main.py").write_bytes(b"changed")
    assert b"Missing or changed" in run(success=False)
