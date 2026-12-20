"""Build one reproducible Wingman add-on. Supply the pinned wheel to build offline."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import urllib.request
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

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
    for path in ("__init__.py", "default_config.yaml", "main.py", "navigation.py",
                 "transport.py", "local_voice.py", "orders.py", "setup.py", "direct.py",
                 "destinations.py",
                 "wingman-nav/main.js", "wingman-nav/module.json", "wingman-nav/icon.svg"):
        data = (SKILL / path).read_bytes()
        if path.endswith(".py"):
            compile(data, path, "exec")
        files[path] = data
    for path in ("LICENSE", "README.md"):
        files[path] = (ROOT / path).read_bytes()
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


def build(wheel: bytes, dest: Path) -> Path:
    source = payload(wheel)
    version = re.search(rb"^version: ([0-9]+\.[0-9]+\.[0-9]+)\r?$",
                        source["default_config.yaml"], re.M)[1].decode()
    # Wingman loads custom main.py as a top-level file. Its dependency
    # directory stays on the import path only during this initial import.
    namespace = "wingman_navigation_v" + version.replace(".", "_")
    files = {
        (f"dependencies/{namespace}/{name}" if name.endswith(".py")
         and not name.startswith("dependencies/") or name.startswith("wingman-nav/") else name): data
        for name, data in source.items()
    }
    files["main.py"] = (
        "import importlib\n\nimportlib.invalidate_caches()\n"
        f'WingmanNavigation = importlib.import_module("{namespace}.main").WingmanNavigation\n'
    ).encode("ascii")
    dest.mkdir(exist_ok=True, parents=True)
    path = dest / f"wingman_navigation-{version}.zip"
    with ZipFile(path, "x") as z:
        for name, data in sorted(files.items()):
            info = ZipInfo(SKILL.name + "/" + name)
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as z:
        if z.testzip() or any(z.read(SKILL.name + "/" + k) != v for k, v in files.items()):
            raise ValueError("Release verification failed")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if args.wheel:
        wheel = args.wheel.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=15) as response:
            if response.geturl() != URL:
                raise ValueError("Unexpected dependency redirect")
            wheel = response.read(500_000)
    package = build(wheel, args.out)
    print(sha256(package.read_bytes()).hexdigest(), package.name)
