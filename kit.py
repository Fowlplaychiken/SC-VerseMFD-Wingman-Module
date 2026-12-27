"""Build the offline Wingman + VerseMFD setup from reviewed public distributions."""

from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

import build

ROOT = build.ROOT / "setup"
LOCK = ROOT / "skills.json"
KIT = "VerseMFD-Wingman-Setup.zip"
MAX_ARCHIVE = 4 * 1024 * 1024
SKILLS = {
    "wingman_navigation": "WingmanNavigation",
    "sc_radio": "ScRadio",
    "enhanced_timers": "EnhancedTimers",
    "wailing_wilma": "WailingWilma",
}


def _hash(body: bytes) -> str:
    return sha256(body).hexdigest()


def fingerprint(files: dict[str, bytes]) -> str:
    # Same format as Install Skills.ps1. File names in the release are ASCII.
    return _hash("".join(sorted(f"{path}\t{_hash(body)}\n" for path, body in files.items())).encode("ascii"))


def _read(url: str, limit: int) -> bytes:
    with urlopen(url, timeout=20) as reply:
        target = urlsplit(reply.geturl())
        if target.scheme != "https" or target.hostname not in {
            "github.com", "raw.githubusercontent.com", "release-assets.githubusercontent.com",
            "objects.githubusercontent.com", "files.pythonhosted.org",
        }:
            raise ValueError("Unexpected package origin")
        body = reply.read(limit + 1)
        if len(body) > limit:
            raise ValueError("Package exceeds the size limit")
        return body


def _pinned(folder: str, spec: dict, cache: Path | None) -> bytes:
    name = f"{folder}-{spec['version']}.zip"
    repo = "Fowlplaychiken/" + spec["repo"]
    if "revision" in spec:
        url = f"https://raw.githubusercontent.com/{repo}/{spec['revision']}/downloads/{name}"
    else:
        url = f"https://github.com/{repo}/releases/download/v{spec['version']}/{name}"
    data = (cache / name).read_bytes() if cache is not None else _read(url, MAX_ARCHIVE)
    if len(data) > MAX_ARCHIVE or _hash(data) != spec["sha256"]:
        raise ValueError("Release fingerprint changed: " + folder)
    return data


def contents(data: bytes, folder: str, identity: str) -> tuple[dict[str, bytes], str]:
    tree, seen = {}, set()
    with ZipFile(BytesIO(data)) as archive:
        info = archive.infolist()
        if len(info) > 256 or sum(m.file_size for m in info) > 16 * 1024 * 1024:
            raise ValueError("Oversized skill")
        for member in info:
            name = member.filename
            parts = name.split("/")
            if (parts[0] != folder or len(parts) < 2 or not name.isascii()
                    or not name.isprintable() or any(c in name for c in '\\:<>"|?*')
                    or any(not p or p.startswith(".") or p.endswith((" ", ".")) for p in parts)
                    or name.casefold() in seen or member.is_dir()
                    or stat.S_ISLNK(member.external_attr >> 16)):
                raise ValueError("Unexpected or duplicate skill path")
            seen.add(name.casefold())
            tree["/".join(parts[1:])] = archive.read(member)
    if not {"default_config.yaml", "main.py", "LICENSE"} <= tree.keys():
        raise ValueError("Incomplete skill")
    config = tree["default_config.yaml"].decode("utf-8-sig")
    fields = {}
    for field in ("name", "version", "api_version", "module"):
        (fields[field],) = re.findall(rf"^{field}: ([^\s]+)\r?$", config, re.M)
    if fields != {"name": identity, "version": fields["version"], "api_version": "3",
                  "module": "skills." + folder + ".main"} or not re.fullmatch(r"\d+\.\d+\.\d+", fields["version"]):
        raise ValueError("Unexpected skill identity")
    return tree, fields["version"]


def assemble(archives: dict[str, bytes], specs: dict) -> tuple[dict[str, bytes], list[dict]]:
    if set(archives) != SKILLS.keys() or set(specs) != SKILLS.keys():
        raise ValueError("Each required skill must be present once")
    files, records, shared = {}, [], None
    for folder, identity in SKILLS.items():
        spec = specs[folder]
        raw = archives[folder]
        if spec["id"] != identity or (folder != "wingman_navigation" and _hash(raw) != spec["sha256"]):
            raise ValueError("Unreviewed skill package")
        tree, version = contents(raw, folder, identity)
        if folder != "wingman_navigation" and version != spec["version"]:
            raise ValueError("Mismatched skill release")
        # Standalone skills each own their imports. Wingman may load any copy first.
        reader = tree["dependencies/sc_panel_link_v1.py"].replace(b"\r\n", b"\n")
        if shared is not None and shared != reader:
            raise ValueError("Incompatible display readers")
        shared = reader
        if any(tuple(map(int, old.split("."))) >= tuple(map(int, version.split(".")))
               for old in spec["upgrade_from"]):
            raise ValueError("Unsafe upgrade list")
        records.append(dict(folder=folder, id=identity, version=version,
                            fingerprint=fingerprint(tree), previous=spec["upgrade_from"]))
        for name, data in tree.items():
            files[f"custom_skills/{folder}/{name}"] = data
    return files, records


def bundle(wheel: bytes, out: Path, cache: Path | None = None) -> Path:
    specs = json.loads(LOCK.read_bytes())
    archives = {folder: _pinned(folder, spec, cache) for folder, spec in specs.items()
                if folder != "wingman_navigation"}
    with TemporaryDirectory() as tmp:
        staging = Path(tmp)
        archives["wingman_navigation"] = build.build(wheel, staging).read_bytes()
        files, records = assemble(archives, specs)
        for existing in (False, True):
            display = build.build_display(wheel, staging, templates_only=existing)
            files["Displays/" + display.name] = display.read_bytes()
    manifest = (json.dumps(records, indent=2) + "\n").encode("ascii")
    files["skills.json"] = manifest
    script = (ROOT / "Install Skills.ps1").read_text(encoding="utf-8")
    if script.count("@SKILLS_HASH@") != 1:
        raise ValueError("Installer needs one manifest pin")
    files["Install Skills.ps1"] = script.replace("@SKILLS_HASH@", _hash(manifest)).encode("utf-8-sig")
    files["START HERE.html"] = (ROOT / "start.html").read_bytes()
    return build._archive(out / KIT, files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Offline folder of pinned skill ZIPs and the websockets wheel")
    parser.add_argument("--out", type=Path, default=build.ROOT / "dist")
    args = parser.parse_args()
    wheel = (args.cache / build.WHEEL).read_bytes() if args.cache else _read(build.URL, 500000)
    result = bundle(wheel, args.out, args.cache)
    print(_hash(result.read_bytes()), result.name)
