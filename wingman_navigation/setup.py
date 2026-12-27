"""Assist with local Windows setup after the caller obtains action-specific consent."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import stat
import subprocess
from ctypes import wintypes
from pathlib import Path
from tempfile import mkdtemp
from typing import NamedTuple
from uuid import UUID


class _Product(NamedTuple):
    name: str
    store_id: str
    family: str
    application: str


_PRODUCTS = {
    "guide": _Product(
        "VerseGuide Desktop", "9PNN60CC01N4",
        "VerseGuide.VerseGuideDesktop_3xejh9t981ba0", "VerseGuideDesktop",
    ),
    "mfd": _Product(
        "VerseMFD", "9NM4M4D0R6M6",
        "VerseGuide.VerseMFD_3xejh9t981ba0", "VerseMFD",
    ),
}
_INSTALLER_FAMILY = "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe"
_ORIGIN_INBOX = 2

# Stable Marketplace identities. Only these exact IDs can use the reviewed MIT bundles.
MARKET_CONTROLS = "wingman-controls-dbz6t"
MARKET_FLIGHT = "wingman-flight-6v7kf"
MARKET_NAV = "wingman-nav-7n9km"
_ORIGIN_STORE = 3
_SYSTEM32 = 0x800
_INSUFFICIENT_BUFFER = 122
_TERMS_OR_NO_SOURCE = {0x8A150012, 0x8A150041, 0x8A150042, 0x8A150046}
_UNSUPPORTED = "Wingman Navigation setup is available on Windows."
_UNVERIFIED = "Windows could not verify the installation. Check Microsoft Store before trying again."
_REVIEW = ("Restart VerseMFD. In Add-ons, then Modules, review Wingman Navigation's permissions "
           "and the VerseGuide add-on. Choose Allow and start if you agree.")
READY_TO_PAIR = "Wingman Navigation is ready for pairing. " + _REVIEW
_MAX_GUIDE_SETTINGS_BYTES = 1024 * 1024
_BUNDLE = Path(__file__).absolute().parent / "wingman-nav"
_CONTROL_BUNDLE = _BUNDLE.with_name("wingman-controls")
_FLIGHT_BUNDLE = _BUNDLE.with_name("wingman-flight")
_FLIGHT_PINS = {
    "module.json": "810e9b556c357536610a8b5069a46478d062426949b3d02fd5d786b25f0092e3",
    "main.js": "69848322f810284f2d1dd7e0f8e2829f501d1e9f6188762572c32044a442a44c",
    "icon.svg": "0d36566323073091eecaa5a8fd6ec5de81545161efec8e6d012fd54a73c2f518",
}
_ORIGINAL_CONTROL_PINS = {
    "icon.svg": "ae23a90310a7b2d512c3a15648cbd876bd1c4632bd3454d57bccc9cef0b93e42",
    "main.js": "1960c2e0cabfc509339d201aee1e066bd36a7756555251234fbae1a30574182a",
    "module.json": "2cc55297cb47dad58f27a0e0c64cb105df66e6cda09cb7e0b2acf42ff00bc95e",
    "panels/alerts/panel.json": "bf4bc0b2062d98d6665c742c6c2c4967bda179a0cda8a054d1a33c7a8854da5a",
    "panels/controls/panel.json": "6bba0445f5d0f6917f4b1690ea379ca663d4c335999dc575e00aab8cee1e06ae",
    "panels/stations/panel.json": "b726a4eb5b7488d3c848de22ef83bd02491588bd791f9a0d8ab05038231add36",
}
_COMPACT_CONTROL_PINS = {
    "icon.svg": "ae23a90310a7b2d512c3a15648cbd876bd1c4632bd3454d57bccc9cef0b93e42",
    "main.js": "ad442e9352a393d857ab2513875e271b9409fdd92b22189f9e0a16a5e29db869",
    "module.json": "5a52412e95bba1ca8772536798304e2520610b5b7a2e0b5ab476f86d7f55a385",
    "panels/alerts/panel.json": "0cbb06413ec6fb73224f1376d56e8bc741e2d995b98dd4be16a7aa30468618d5",
    "panels/chatter/panel.json": "33739692e309c014c99d4bc01ec1fcc66a3813cc3ff0a1307ad8bb01d32cfa90",
    "panels/controls/panel.json": "f0c7ccba8006afd3aee69d587b06cd782e69b48a8ad8fd44bf22e7182d94fc1a",
    "panels/presets/panel.json": "0d45c8b3a4fad2cb735f3355c222e28c556df9d36ecbc50c27eed48698bfeb3f",
    "panels/radio/panel.json": "eadd306213638a9f69dadeecd580e5eb27232027c7c21da9d4d0faafd245d599",
    "panels/stations/panel.json": "93949424f670ffdb4c871b9384155de8c3e5358ad16a7a031f3e0463fd6f4d7c",
    "panels/timers/panel.json": "3999af3b17a7d5c16ece78f080b6a5e1467fe6a12f114d2637dc71c973d35cb2",
    "panels/volume/panel.json": "656094829a821f6e1488ba8896427776a8389af70a6783265f7412ce67dbe323",
    "panels/wilma/panel.json": "393c0f2bfab6b0166a92e2e24ee0292a41d27aa45be7669867ab46e4d6b2a75a",
}
_LOCAL_012_PINS = {
    "icon.svg": "ae23a90310a7b2d512c3a15648cbd876bd1c4632bd3454d57bccc9cef0b93e42",
    "main.js": "5091f83f9b70f188a787925cca3074b9cc3ce3b584e82b88dd6b922edacc52e7",
    "module.json": "d3eeb9c42ddbddfbacade17ebb62b9195e342f8c4979f59ab8731930378af8a5",
    "panels/alerts/panel.json": "0cbb06413ec6fb73224f1376d56e8bc741e2d995b98dd4be16a7aa30468618d5",
    "panels/chatter/panel.json": "a5c4b3ec79b3813d6c784f88b2ccd1ade6839aecfa6b91cd47f8ce1707c109c1",
    "panels/controls/panel.json": "f0c7ccba8006afd3aee69d587b06cd782e69b48a8ad8fd44bf22e7182d94fc1a",
    "panels/presets/panel.json": "aad228f415e85b6933a699be7a07f08dad0f8211f22a14859c55082407426780",
    "panels/radio/panel.json": "6a0e90966831ee7f11721fe5dd8fe9c5d7007805493565eea38f5c41495193cd",
    "panels/stations/panel.json": "93949424f670ffdb4c871b9384155de8c3e5358ad16a7a031f3e0463fd6f4d7c",
    "panels/timers/panel.json": "ded916716abe97c05f5355191e70822b2fe38893afcbea85a652994ef8dc7a5b",
    "panels/volume/panel.json": "ca85a4e95921f634c94ce88f9a587f053d2eb0bee59e8f37938d5e25e1f06fcf",
    "panels/watch/panel.json": "f22f5516ef419da79e8445999196f775adf2043bc2ab00cd9aa512a834d66ba5",
    "panels/wilma/panel.json": "fe6a7f6222e214218271a7f1edfba5a38e9b23228032ec7d5796f425c20fc0ad",
}
# Marketplace exports are separate, reviewed MIT copies.
_MARKET_012_PINS = {
    "LICENSE": "3295b860779c06d9e12525a295d35d24e65eef534e1943331474ef851b280cef",
    "icon.svg": "ae23a90310a7b2d512c3a15648cbd876bd1c4632bd3454d57bccc9cef0b93e42",
    "main.js": "9452e961485f62c6d809da2cb4db548751b2123a20031201d7e31b4a57ae89d8",
    "module.json": "8fc5f9ffd72b7d644aa50312cbf09ad6927168841af1fe2f076221c1384ab399",
    "panels/alerts/panel.json": "d27adbdd3f1cb03b4a7862dcaddb6c9378f5d6c7bd6adfe720b67a053a2cdc8c",
    "panels/chatter/panel.json": "90e8b17faad9a0f701e600762c4be358c567388a206fabb22e53ed5f6625840c",
    "panels/controls/panel.json": "7ca3a867a96c59f1003107d1bfd85fdb33bd0190195d28f5b9533a575b651217",
    "panels/presets/panel.json": "b206819c8430df00f02c7ef24114d384942a7c92da5aa1c7549b97c8c5f46b13",
    "panels/radio/panel.json": "987debc026c5caa1a8ea208bdf0692728ac570ac0379556589ba0b9922c2db89",
    "panels/stations/panel.json": "8453ad6e2379591f407ff09cdee60348abf75d1c000b4a7bf0cda1798eab550c",
    "panels/timers/panel.json": "3968377e5d29cb4585c86cd336468ac6a5fce6bd90b3e52a4ac75a4d517a0b68",
    "panels/volume/panel.json": "8563e0dd0a975185afd203004c6810298bc75567467e8da3e34835bf3adce778",
    "panels/watch/panel.json": "c8669a64b97b31690ca2d87a5871b931e2a4ed64129f1cb866d1b1c5f29d8e8d",
    "panels/wilma/panel.json": "830c4673e5bc2d806ddc063bbd8c398b8dc4b94cf55e917dfb9e60fa9c406248",
}
_LOCAL_013_PINS = {
    **_LOCAL_012_PINS,
    "module.json": "7584e64644c3b3e0c39635b2ec6ab15cfa08ae485707f73227b5566927280602",
    "main.js": "55e345dc09636b1e11ab30e98ed59e5a12e5f19f5bd8d1d6ae6a9fcb57ef27c5",
    "panels/volume/panel.json": "067de698dbcae78a1749618332d838d02d6a0bb33a607c92564c3bbe612ac310",
    "panels/presets/panel.json": "13af9c9975f019d5fd4cbb0219ce2ee3a828460c169ff117f955d757df272087",
    "panels/timers/panel.json": "1c4945800e2ff3be91b0e9510dd63a595e4f006c498f2323ac2b1b6cc4b896fb",
}
_MARKET_013_PINS = {
    **_MARKET_012_PINS,
    "module.json": "f33daa78782695fcf9b22bc16e592b683a932646dc54e85194de2003e9f3cd78",
    "main.js": "c3dc7e2231d3084c19925d753329473551ccfb6aefface6414b440de57c67846",
    "panels/volume/panel.json": "5b4e46156d8b496ea8bf2e3c69ec3f128c9425517b6e1a6a61326c436dea918e",
    "panels/presets/panel.json": "0be7e4d1c081f37de4cb5016d05707a88f767eb1b898018cb10fa23ed619ebb7",
    "panels/timers/panel.json": "8b44fca902a539ff41396da697e356657ef0c54c277373c61ae630c8a5ff7216",
}
_LOCAL_014_PINS = {
    **_LOCAL_013_PINS,
    "module.json": "02b84a6fdf0610cab7f52b34bcaf33ea3b5d26c962ddb446fe57f37ab5deb9a5",
    "main.js": "ce716f22240a20906c814eaa426c38507fbf76a7521b6d3b5e85c0050fc4ba1d",
    "panels/audio/panel.json": "9ab35f6c50781866db13369c6a661808a0a93983d2b9fbad0b0ed6aec47326f8",
}
_MARKET_014_PINS = {
    **_MARKET_013_PINS,
    "module.json": "2e05e8b6850df24ac83efe5d1f815541177558dc1eb49a16a6779ae8820e82b0",
    "main.js": "faf7cde4e889c73c12a816a685579d386953cc881a6875b32418b08fa16cef49",
    "panels/audio/panel.json": "037a27f8322a2deab09df451986d178297d645b38e1c2484e4a9f0e6d425d161",
}
_CONTROL_PINS = {
    **_LOCAL_014_PINS,
    "module.json": "658434d7fc6a76245876c074e039bb8671aa4c086ed69b333b926d2c7791a26d",
    "main.js": "9fd36b499a021cd0003c856ca62b5dd7c8a9b237a51c0306e0beb103c48a13f7",
}
_MARKET_CONTROL_PINS = {
    **_MARKET_014_PINS,
    "module.json": "d6f582f6b68f3b2f8d901e94fa3a99f04907e60798fb1992926b1d89217ca0a2",
    "main.js": "ff4248c4d7e8561dc9bf70edea73683986940830b3276b56ef803403add613d3",
}
_MARKET_FLIGHT_PINS = {
    "LICENSE": "3295b860779c06d9e12525a295d35d24e65eef534e1943331474ef851b280cef",
    "icon.svg": "0d36566323073091eecaa5a8fd6ec5de81545161efec8e6d012fd54a73c2f518",
    "main.js": "1c0c035603c5b258dea424818b95a799db3da545ab9c2a472abab0f1d96091ae",
    "module.json": "73a62ae1e9c6238f6ee3587dfbca58d684a15adf607a6d30c4aa8e682837c7c7",
}
_MARKET_NAV_PINS = {
    "LICENSE": "3295b860779c06d9e12525a295d35d24e65eef534e1943331474ef851b280cef",
    "icon.svg": "651218bbcc7a51797bce66e01653bd7bacc1264aa65c7eb298d0e0e72983462b",
    "main.js": "3085ca5b0c0f31693c7a208127081ba13ab461cb56be5af1d50bf7de803d0ac6",
    "module.json": "42be27c3ae26f60836cf86a8bc3c6301af0f5321a5cc474a4a7c5557aaade6b4",
}
_PREVIOUS_SHA256 = {
    "module.json": "4627b6aa8b39f2499ee6938b2ec1971cb24bd4e7bd35dd7da8ebc79512f7ff73",
    "main.js": "b327f175b4fc240c5df68a867e55434c15c73deec1afb416a888c049f792725e",
    "icon.svg": "651218bbcc7a51797bce66e01653bd7bacc1264aa65c7eb298d0e0e72983462b",
}
_LOCAL_011_SHA256 = {
    "module.json": "19f3835a044d361b97d535ed66e06ae9370349e26618d29cc70db2af56c57d22",
    "main.js": "960ff83b4e46d6d0a9340fae49284c0489a6735eefb61dbde39619f449d1e742",
    "icon.svg": _PREVIOUS_SHA256["icon.svg"],
}
_BUNDLE_SHA256 = {
    **_LOCAL_011_SHA256,
    "module.json": "0f92da8a9431f4c21aefacd458d023f6641963e687a5d259db546c64e21e805e",
}
_UPDATE = "Say update the navigation bridge, then restart VerseMFD."
_MARKETPLACE = (
    "Wingman Navigation is listed in the VerseMFD Marketplace. Say 'Open the Wingman Navigation listing' to review it. "
    "The listing does not grant access. Choose Add to VerseMFD to review permissions."
)
_DUPLICATE = (
    "Two Wingman Navigation copies are installed. In VerseMFD Add-ons, keep the Marketplace copy, "
    "remove the older local copy and restart VerseMFD. Then check navigation setup again."
)
_TELEMETRY = {
    "plugins.verseguide." + suffix
    for suffix in (
        "link.connected", "telemetry.live", "route.active", "route.stale", "route.fix.time_ms",
        "route.fix.uncertainty_m", "route.arrived", "route.heading_deg", "route.heading_kind",
        "route.distance_m", "guide.state", "guide.heading_deg", "guide.bearing_deg",
        "guide.turn_deg", "guide.on_course", "guide.distance_m", "guide.below_m",
        "guide.estimated", "guide.drift_m", "guide.warning", "guide.arrived", "guide.eta_s",
        "spot.active", "spot.track_lost", "spot.stale", "spot.source", "spot.fix_time_ms",
        "sun.known", "sun.is_day", "sun.rise_in_s", "sun.set_in_s",
    )
} | {
    f"plugins.verseguide.overlay.{panel}.{field}"
    for panel in ("route", "guide", "card", "extra1", "extra2")
    for field in ("visible", "available")
}


def _system_dll(name: str) -> ctypes.WinDLL:
    return ctypes.WinDLL(name, winmode=_SYSTEM32)


def _package_version(full_name: str, family: str) -> tuple[int, ...] | None:
    name, publisher = family.rsplit("_", 1)
    match = re.fullmatch(
        rf"{re.escape(name)}_([0-9]{{1,5}}(?:\.[0-9]{{1,5}}){{3}})"
        rf"_(?:x86|x64|arm|arm64|neutral)__{re.escape(publisher)}",
        full_name,
        re.IGNORECASE,
    )
    if match is None:
        return None
    version = tuple(map(int, match[1].split(".")))
    return version if max(version) <= 65535 else None


def _registered_packages(family: str, origins: tuple[int, ...]) -> list[tuple[tuple[int, ...], str]]:
    kernel = _system_dll("kernel32.dll")
    find = kernel.GetPackagesByPackageFamily
    uint_ptr = ctypes.POINTER(wintypes.UINT)
    find.argtypes = (
        wintypes.LPCWSTR, uint_ptr, ctypes.POINTER(wintypes.LPWSTR), uint_ptr, wintypes.LPWSTR,
    )
    find.restype = wintypes.LONG
    count, length = wintypes.UINT(), wintypes.UINT()
    result = find(family, ctypes.byref(count), None, ctypes.byref(length), None)
    if result == 0 and not count.value:
        return []
    if result != _INSUFFICIENT_BUFFER or not count.value or not length.value:
        raise OSError("Package query failed")
    names = (wintypes.LPWSTR * count.value)()
    buffer = ctypes.create_unicode_buffer(length.value)
    if find(family, ctypes.byref(count), names, ctypes.byref(length), buffer):
        raise OSError("Package query changed or failed")

    get_origin = _system_dll("kernelbase.dll").GetStagedPackageOrigin
    get_origin.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    get_origin.restype = wintypes.LONG
    packages = []
    for name in names[:count.value]:
        version = _package_version(name, family) if name else None
        if version is None:
            continue
        origin = ctypes.c_int()
        if get_origin(name, ctypes.byref(origin)):
            raise OSError("Package origin unavailable")
        if origin.value in origins:
            packages.append((version, name))
    return sorted(packages, reverse=True)


def _verified_version(product: _Product) -> str | None:
    packages = _registered_packages(product.family, (_ORIGIN_STORE,))
    return ".".join(map(str, packages[0][0])) if packages else None


def app_version(app: str) -> str | None:
    """Return the version of the named Store app registered to this Windows user."""
    product = _PRODUCTS.get(app)
    if os.name != "nt" or product is None:
        return None
    try:
        return _verified_version(product)
    except (AttributeError, OSError):
        return None


def _winget_executable() -> Path | None:
    packages = _registered_packages(_INSTALLER_FAMILY, (_ORIGIN_STORE, _ORIGIN_INBOX))
    if not packages:
        return None
    get_path = _system_dll("kernel32.dll").GetPackagePathByFullName
    get_path.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR)
    get_path.restype = wintypes.LONG
    name = packages[0][1]
    length = wintypes.UINT()
    if get_path(name, ctypes.byref(length), None) != _INSUFFICIENT_BUFFER or not length.value:
        return None
    buffer = ctypes.create_unicode_buffer(length.value)
    if get_path(name, ctypes.byref(length), buffer):
        return None
    package = Path(buffer.value)
    if package.name.casefold() != name.casefold():
        return None
    _plain_directory(package)
    executable = package / "winget.exe"
    _plain_file(executable)
    return executable


def _winget(executable: Path, args: list[str], timeout: int, *, capture: bool = False):
    return subprocess.run(
        [str(executable), *args], shell=False, cwd=executable.parent,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout, check=False,
    )


def _official_store_source(executable: Path) -> bool:
    result = _winget(executable, ["source", "export", "--name", "msstore", "--disable-interactivity"], 10, capture=True)
    if result.returncode != 0:
        return False
    try:
        source = json.loads(result.stdout.decode("utf-8-sig"))
    except (UnicodeError, ValueError):
        return False
    return isinstance(source, dict) and all(
        source.get(key) == value
        for key, value in {
            "Name": "msstore", "Type": "Microsoft.Rest", "Identifier": "StoreEdgeFD",
            "Arg": "https://storeedgefd.dsx.mp.microsoft.com/v9.0",
        }.items()
    )


def _open_store(product: _Product) -> str:
    try:
        os.startfile(f"ms-windows-store://pdp/?ProductId={product.store_id}")
    except OSError:
        return f"Microsoft Store could not open. Open it from Start and search for {product.name}."
    return f"Microsoft Store opened for {product.name}. Review any terms and select Get or Install."


def install_app(app: str) -> str:
    """Install the named free Store app after explicit consent, on a worker thread."""
    product = _PRODUCTS.get(app)
    if os.name != "nt":
        return _UNSUPPORTED
    if product is None:
        return "Choose VerseGuide Desktop or VerseMFD."

    try:
        version = _verified_version(product)
    except (AttributeError, OSError):
        return _UNVERIFIED
    if version:
        return f"{product.name} {version} is already installed."

    try:
        executable = _winget_executable()
        usable = executable is not None and _official_store_source(executable)
    except (AttributeError, OSError, subprocess.TimeoutExpired):
        usable = False
    if not usable or executable is None:
        return _open_store(product)

    try:
        result = _winget(executable, [
            "install", "--exact", "--id", product.store_id, "--source", "msstore",
            "--silent", "--disable-interactivity", "--no-upgrade",
        ], 120)
    except OSError:
        return _open_store(product)
    except subprocess.TimeoutExpired:
        return _UNVERIFIED
    try:
        version = _verified_version(product)
    except (AttributeError, OSError):
        return _UNVERIFIED
    if version:
        return f"{product.name} {version} is installed."
    if (result.returncode & 0xFFFFFFFF) in _TERMS_OR_NO_SOURCE:
        return _open_store(product)
    return _UNVERIFIED


def _guid(value: str):
    return (ctypes.c_ubyte * 16).from_buffer_copy(UUID(value).bytes_le)


def _activate(aumid: str) -> None:
    ole = _system_dll("ole32.dll")
    initialized = ole.CoInitializeEx(None, 0)
    if initialized < 0 and initialized != -2147417850:  # RPC_E_CHANGED_MODE: use the existing apartment.
        raise OSError("Windows activation initialization failed")

    manager = ctypes.c_void_p()
    try:
        create = ole.CoCreateInstance
        create.argtypes = (ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        create.restype = ctypes.HRESULT
        clsid = _guid("45ba127d-10a8-46ea-8ab7-56ea9078943c")
        iid = _guid("2e941141-7f97-4756-ba1d-9decde894a3d")
        if create(clsid, None, 4, iid, ctypes.byref(manager)) < 0:  # CLSCTX_LOCAL_SERVER
            raise OSError("Windows activation manager unavailable")
        methods = ctypes.cast(manager, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(methods[2])
        activate = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        )(methods[3])
        try:
            if activate(manager, aumid, None, 0, ctypes.byref(wintypes.DWORD())) < 0:
                raise OSError("Windows activation failed")
        finally:
            release(manager)
    finally:
        if initialized >= 0:
            ole.CoUninitialize()


def open_app(app: str) -> str:
    """Open the named Store app at its fixed registered identity after consent."""
    product = _PRODUCTS.get(app)
    if os.name != "nt":
        return _UNSUPPORTED
    if product is None:
        return "Choose VerseGuide Desktop or VerseMFD."
    if not app_version(app):
        return f"Install {product.name} from Microsoft Store first."
    try:
        _activate(f"{product.family}!{product.application}")
    except (AttributeError, OSError):
        return f"Windows could not open {product.name}. Open it from Start."
    if app == "guide":
        return "VerseGuide Desktop started. Check the system tray for its Connect screen."
    return "VerseMFD started. Check Add-ons, then Modules, for Wingman Navigation."


def open_navigation(current) -> str:
    """Open only the two known Store apps on an explicit, still-current turn."""
    if os.name != "nt":
        return _UNSUPPORTED
    apps = ("guide", "mfd")
    missing = [_PRODUCTS[key].name for key in apps if not app_version(key)]
    if missing:
        return "Install " + " and ".join(missing) + " from Microsoft Store first."
    for key in apps:
        if not current():
            return "Navigation startup interrupted."
        product = _PRODUCTS[key]
        try:
            _activate(f"{product.family}!{product.application}")
        except (AttributeError, OSError):
            return f"Windows couldn't open {product.name}. Open it from Start."
    return "Opened VerseGuide Desktop and VerseMFD. Say check navigation setup to verify the link."


def _local_app_data() -> Path:
    shell = _system_dll("shell32.dll")
    known_folder = shell.SHGetKnownFolderPath
    known_folder.argtypes = (ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p))
    known_folder.restype = ctypes.HRESULT
    app_data = ctypes.c_void_p()
    folder = _guid("f1b32785-6fba-4fcf-9d55-7b8e7f157091")
    result = known_folder(folder, 0, None, ctypes.byref(app_data))
    try:
        if result < 0 or not app_data.value:
            raise OSError("Local app data unavailable")
        return Path(ctypes.wstring_at(app_data))
    finally:
        if app_data.value:
            release = _system_dll("ole32.dll").CoTaskMemFree
            release.argtypes = (ctypes.c_void_p,)
            release.restype = None
            release(app_data)


def _plain_mode(path: Path) -> int:
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError("Reparse point")
    return info.st_mode


def _plain_directory(path: Path) -> None:
    if not path.is_absolute() or not re.fullmatch(r"[A-Za-z]:", path.drive) or ".." in path.parts:
        raise OSError("Expected local directory")
    for part in (*reversed(path.parents), path):
        if not stat.S_ISDIR(_plain_mode(part)):
            raise OSError("Expected plain directory")


def _plain_file(path: Path) -> None:
    if not stat.S_ISREG(_plain_mode(path)):
        raise OSError("Expected plain file")


def _unique_settings_object(items: list[tuple[str, object]]) -> dict[str, object]:
    settings = dict(items)
    if len(settings) != len(items):
        raise ValueError("Duplicate settings key")
    return settings


def _guide_settings() -> dict[str, object] | None:
    if not app_version("guide"):
        return None
    try:
        local_state = _local_app_data() / "Packages" / _PRODUCTS["guide"].family / "LocalState"
        path = local_state / "settings.json"
        _plain_directory(local_state)
        _plain_file(path)
        with path.open("rb") as file:
            data = file.read(_MAX_GUIDE_SETTINGS_BYTES + 1)
        if len(data) > _MAX_GUIDE_SETTINGS_BYTES:
            return None
        settings = json.loads(data, object_pairs_hook=_unique_settings_object)
    except (AttributeError, OSError, ValueError, RecursionError):
        return None
    return settings if isinstance(settings, dict) else None


def radar_slot() -> str | None:
    """Return the uniquely assigned planetary radar slot, whether visible or hidden."""
    return _radar_slot(_guide_settings())


def _radar_slot(settings) -> str | None:
    overlays = settings.get("extra_overlays") if settings else None
    if (
        not isinstance(overlays, list) or len(overlays) != 2
        or not all(isinstance(overlay, dict) for overlay in overlays)
    ):
        return None
    cards = [overlay.get("card") for overlay in overlays]
    if any(card is not None and not isinstance(card, str) for card in cards):
        return None
    if cards.count("planetary-radar") == 1:
        return ("extra1", "extra2")[cards.index("planetary-radar")]
    if cards.count("planetary-radar") == 2:
        # A disabled card can remain saved. Only prefer an unambiguous active slot.
        for index in (0, 1):
            if overlays[index].get("on") is True and overlays[1-index].get("on") is False:
                return ("extra1", "extra2")[index]
    return None


def radar_setup(preference: str) -> tuple[str | None, str]:
    """Read settings once. A configured overlay need not be on screen."""
    if preference not in ("auto", "extra1", "extra2"):
        return None, "Choose the Planetary Radar slot in Wingman Navigation first."
    settings = _guide_settings()
    slot = _radar_slot(settings) if preference == "auto" else preference
    if not slot:
        return None, "In VerseGuide Desktop settings, select Planetary Radar under Card for one extra overlay."
    extras = settings.get("extra_overlays") if settings else None
    index = 0 if slot == "extra1" else 1
    if isinstance(extras, list) and len(extras) == 2 and isinstance(extras[index], dict):
        if extras[index].get("on") is False:
            card = "Planetary Radar" if preference == "auto" else "your radar"
            return slot, f"In VerseGuide Desktop settings, open Extra overlay {index + 1} and select {card} under Card."
    return slot, ""


def local_api_status() -> bool | None:
    """Return the explicit VerseGuide Desktop Local API setting, if known."""
    settings = _guide_settings()
    enabled = settings.get("local_api") if settings else None
    return enabled if isinstance(enabled, bool) else None


def _verified_bundle(directory: Path, expected=None, *, installed=False, module_id="wingman-nav") -> dict[str, bytes]:
    expected = _BUNDLE_SHA256 if expected is None else expected
    _plain_directory(directory)
    names = {entry.name for entry in directory.iterdir()}
    if installed and "vg-exempt.json" in names:
        # Only VerseMFD can validate this receipt or decide to share live data.
        # Never stage, copy, replace or infer access from it.
        _plain_file(directory / "vg-exempt.json")
        names.remove("vg-exempt.json")
    if names != expected.keys():
        raise ValueError("Unexpected bridge files")
    content = {}
    for name, digest in expected.items():
        path = directory / name
        _plain_file(path)
        with path.open("rb") as file:
            data = file.read(65537)
        if len(data) > 65536 or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Bridge file changed")
        content[name] = data
    manifest = json.loads(content["module.json"])
    permissions = manifest["permissions"]
    telemetry = permissions["telemetry"]
    if (
        manifest["id"] != module_id or manifest["run"] != {"script": "main.js"}
        or manifest["icon"] != "icon.svg" or set(permissions) != {"telemetry", "link", "actions"}
        or permissions["link"] is not True or permissions["actions"] is not True
        or len(telemetry) != len(_TELEMETRY) or set(telemetry) != _TELEMETRY
    ):
        raise ValueError("Bridge permissions changed")
    return content


def _modules_directory() -> Path:
    return _local_app_data() / "Packages" / _PRODUCTS["mfd"].family / "LocalState" / "modules"


def _verified_controls(directory: Path, expected=None) -> dict[str, bytes]:
    """No alternate scripts, junctions or user-supplied action definitions."""
    _plain_directory(directory)
    pins = dict(_CONTROL_PINS if expected is None else expected)
    if "LICENSE" not in pins and (directory / "LICENSE").exists():
        pins["LICENSE"] = "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"
    tree = {directory: set()}
    for name in pins:
        current = directory
        for part in name.split("/"):
            tree.setdefault(current, set()).add(part)
            current /= part
    for folder, names in tree.items():
        _plain_directory(folder)
        if {entry.name for entry in folder.iterdir()} != names:
            raise ValueError("Unexpected control files")
    content = {}
    for name, digest in pins.items():
        path = directory / name
        _plain_file(path)
        with path.open("rb") as source:
            data = source.read(65537)
        if len(data) > 65536 or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Control file changed")
        content[name] = data
    return content


class InstalledModule(NamedTuple):
    module_id: str
    version: str


def _present(folder: Path) -> bool:
    try:
        _plain_mode(folder)
    except FileNotFoundError:
        return False
    return True


def _optional_module(local: str, published: str, releases, market_releases) -> InstalledModule | None:
    """Select one verified installation. Never mix a local panel with a Marketplace peer."""
    if os.name != "nt":
        return None
    try:
        modules = _modules_directory()
        _plain_directory(modules)
        if _present(modules / published):
            if _present(modules / local):
                return None  # Which copy owns a panel depends on the app's load order.
            local, releases = published, market_releases
        for version, pins in releases:
            try:
                _verified_controls(modules / local, pins)
                return InstalledModule(local, version)
            except ValueError:
                continue
    except (OSError, ValueError):
        pass
    return None


def flight_module() -> str:
    match = _optional_module("wingman-flight", MARKET_FLIGHT,
                             (("0.1.0", _FLIGHT_PINS),), (("0.1.0", _MARKET_FLIGHT_PINS),))
    return match.module_id if match else ""


def flight_installed() -> bool:
    return bool(flight_module())


def control_installation() -> InstalledModule | None:
    return _optional_module(
        "wingman-controls", MARKET_CONTROLS,
        (("0.1.5", _CONTROL_PINS), ("0.1.4", _LOCAL_014_PINS),
         ("0.1.3", _LOCAL_013_PINS), ("0.1.2", _LOCAL_012_PINS),
         ("0.1.1", _COMPACT_CONTROL_PINS), ("0.1.0", _ORIGINAL_CONTROL_PINS)),
        (("0.1.5", _MARKET_CONTROL_PINS), ("0.1.4", _MARKET_014_PINS), ("0.1.3", _MARKET_013_PINS),
         ("0.1.2", _MARKET_012_PINS)),
    )


def controls_help() -> str:
    """Explain a failed installation check without exposing paths or reading link secrets."""
    if os.name != "nt" or not app_version("mfd"):
        return "Open the Microsoft Store version of VerseMFD on this PC."
    try:
        modules = _modules_directory()
        if _present(modules):
            _plain_directory(modules)
            local = _present(modules / "wingman-controls")
            market = _present(modules / MARKET_CONTROLS)
            if local and market:
                return "Two copies of Wingman Controls found. Keep just one in VerseMFD Add-ons."
            if local or market:
                return ("I couldn't verify Wingman Controls. Update the Wingman Navigation skill "
                        "and Wingman Controls from the same setup ZIP.")
    except (OSError, ValueError):
        return "I couldn't check Wingman Controls. Check VerseMFD Add-ons on this PC."
    return "Say “Install Wingman Controls”, then allow it under Add-ons in VerseMFD."


def control_version() -> str:
    """Only advertise the tuner to a verified deck that understands it."""
    found = control_installation()
    return found.version if found else ""


def controls_installed() -> bool:
    return bool(control_version())


def install_controls() -> str:
    """Stage an optional local panel pack. Only VerseMFD can grant its permissions."""
    return _install_optional("Wingman Controls", _CONTROL_BUNDLE, _CONTROL_PINS,
                             "Enable tablet controls on one Wingman.")


def install_flight() -> str:
    """The seat signal also works for a voice-only pilot with no tablet."""
    return _install_optional("Wingman Flight", _FLIGHT_BUNDLE, _FLIGHT_PINS,
                             "Enable Star Citizen telemetry for pilot checks.")


def _install_optional(label: str, bundle: Path, pins: dict, hint: str) -> str:
    if os.name != "nt":
        return _UNSUPPORTED
    if not app_version("mfd"):
        return "Install VerseMFD from Microsoft Store first."
    review = f"In VerseMFD, review {label} under Add-ons. {hint}"
    try:
        modules = _modules_directory()
        _plain_directory(modules.parent)
        modules.mkdir(exist_ok=True)
        _plain_directory(modules)
        destination = modules / bundle.name
        market = MARKET_CONTROLS if bundle == _CONTROL_BUNDLE else MARKET_FLIGHT
        if _present(modules / market):
            if _present(destination):
                return f"There are two copies of {label}. Keep one under VerseMFD Add-ons."
            if (controls_installed() if bundle == _CONTROL_BUNDLE else flight_installed()):
                return f"{label} is installed. " + review
            return f"An existing Marketplace copy of {label} differs. I left it alone."
        try:
            _plain_mode(destination)
        except FileNotFoundError:
            pass
        else:
            try:
                _verified_controls(destination, pins)
            except (OSError, ValueError):
                if ((bundle == _CONTROL_BUNDLE and control_version() in {"0.1.4", "0.1.5"})
                        or (bundle == _FLIGHT_BUNDLE and flight_installed())):
                    return f"{label} is installed. " + review
                if bundle == _CONTROL_BUNDLE and controls_installed():
                    if control_version() == "0.1.3":
                        return ("Your existing controls still work. Update Wingman Controls "
                                "and import the new Flight Deck for the compact radio.")
                    if control_version() == "0.1.2":
                        return ("Your existing controls still work. Import Flight Deck in VerseMFD "
                                "for the volume presets and countdown bars.")
                    return ("Your original controls still work. Import Flight Deck in VerseMFD "
                            "and review Wingman Controls for the six separate panels.")
                return f"An existing {label} add-on differs. I left it alone."
            return f"{label} is installed. " + review
        content = _verified_controls(bundle, pins)
        stage = Path(mkdtemp(prefix=f"{bundle.name}-stage-", dir=modules.parent))
        try:
            _plain_directory(stage)
            for name, data in content.items():
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                _plain_directory(target.parent)
                with target.open("xb") as file:
                    file.write(data)
            _verified_controls(stage, pins)
            _plain_directory(modules)
            # Windows rename refuses to replace an existing installation.
            stage.rename(destination)
        finally:
            try:
                _plain_directory(stage)
                for name in content:
                    _plain_directory((stage / name).parent)
                    (stage / name).unlink(missing_ok=True)
                parents = {p for name in content for p in Path(name).parents}
                for folder in sorted(parents, key=lambda p: len(p.parts), reverse=True):
                    if (stage / folder).is_dir():
                        _plain_directory(stage / folder)
                        (stage / folder).rmdir()
            except OSError:
                pass
        _verified_controls(destination, pins)
    except (OSError, ValueError):
        return f"Couldn't verify {label}. Check the VerseMFD add-ons folder."
    return "Restart VerseMFD. " + review


def _stage_new_bridge(modules: Path, content: dict[str, bytes]) -> None:
    _plain_directory(modules)
    stage = Path(mkdtemp(prefix="wingman-nav-stage-", dir=modules.parent))
    try:
        _plain_directory(stage)
        for name, data in content.items():
            with (stage / name).open("xb") as file:
                file.write(data)
        _verified_bundle(stage)
        _plain_directory(modules)
        # On Windows rename fails if the destination already exists.
        stage.rename(modules / "wingman-nav")
    finally:
        try:
            _plain_directory(stage)
            for name in content:
                (stage / name).unlink(missing_ok=True)
            stage.rmdir()
        except OSError:
            pass


def _previous_bridge(directory: Path) -> str | None:
    for version, pin in (("0.1.1", _LOCAL_011_SHA256), ("0.1.0", _PREVIOUS_SHA256)):
        try:
            _verified_bundle(directory, pin)
        except (OSError, ValueError):
            continue
        return version
    return None


class _DuplicateBridge(ValueError):
    pass


class _OutdatedBridge(ValueError):
    pass


def _navigation_module() -> str:
    """Select the one installed, reviewed bridge. Access still depends on live readings."""
    modules = _modules_directory()
    _plain_directory(modules)
    local = modules / "wingman-nav"
    public = modules / MARKET_NAV
    if _present(public):
        if _present(local):
            raise _DuplicateBridge
        _verified_bundle(public, _MARKET_NAV_PINS, installed=True, module_id=MARKET_NAV)
        return MARKET_NAV
    try:
        _verified_bundle(local, installed=True)
    except ValueError:
        # 0.1.1 has identical runtime code and predates the contact change.
        try:
            _verified_bundle(local, _LOCAL_011_SHA256, installed=True)
        except ValueError:
            _verified_bundle(local, _PREVIOUS_SHA256, installed=True)
            raise _OutdatedBridge
    return "wingman-nav"


def navigation_module() -> str:
    """Do not connect via a stale link file after removal, a change or a duplicate install."""
    try:
        return _navigation_module()
    except (AttributeError, OSError, ValueError):
        return ""


def _upgrade_bridge(modules: Path, content: dict[str, bytes], version: str) -> str:
    # Keep rollback outside the directory VerseMFD scans. Windows renames
    # refuse an existing target, including a prior backup or a new add-on.
    destination = modules / "wingman-nav"
    pin = {"0.1.0": _PREVIOUS_SHA256, "0.1.1": _LOCAL_011_SHA256}[version]
    backup = modules.parent / ("wingman-nav-backup-" + version)
    try:
        _verified_bundle(destination, pin)
        if destination.resolve() != destination or backup.resolve() != backup:
            raise OSError("Unexpected add-on path")
        destination.rename(backup)
    except (OSError, ValueError):
        return "Couldn't save the prior bridge. I left the existing add-on alone."
    try:
        _verified_bundle(backup, pin)
        _stage_new_bridge(modules, content)
        _verified_bundle(destination)
    except (OSError, ValueError):
        try:
            _plain_directory(modules)
            _verified_bundle(backup, pin)
            backup.rename(destination)
        except (OSError, ValueError):
            return "Check the Wingman Navigation add-on and its backup before continuing."
        return "The update failed. I restored the previous navigation bridge."
    return "Navigation bridge updated. " + _REVIEW


def _needs_marketplace(version: str) -> bool:
    # Windows Store registrations return four numeric components.
    return tuple(map(int, version.split("."))) >= (1, 0, 12)


def install_bridge(*, update=False) -> str:
    """Stage the fixed bridge into the Store app's data directory after consent."""
    if os.name != "nt":
        return _UNSUPPORTED
    mfd = app_version("mfd")
    if not mfd:
        return "Install VerseMFD from Microsoft Store first."
    if _needs_marketplace(mfd):
        try:
            installed = _navigation_module()
        except (FileNotFoundError, _OutdatedBridge):
            return _MARKETPLACE
        except _DuplicateBridge:
            return _DUPLICATE
        except (AttributeError, OSError, ValueError):
            return "Review the existing Wingman Navigation add-on before making changes."
        if installed == MARKET_NAV:
            return ("Wingman Navigation is installed. Use the VerseMFD Marketplace for updates. "
                    "Say 'Check navigation setup' to test the connection.")
        return ("A local copy of Wingman Navigation is installed. Use the VerseMFD Marketplace for updates. "
                "Keep only one copy and restart VerseMFD after switching.")
    try:
        content = _verified_bundle(_BUNDLE)
    except (OSError, ValueError):
        return "The bundled Wingman Navigation files could not be verified. Use a verified copy of the module."
    try:
        modules = _modules_directory()
        _plain_directory(modules.parent)
    except FileNotFoundError:
        return "Open VerseMFD once, then ask to install Wingman Navigation again."
    except (AttributeError, OSError):
        return "Wingman Navigation could not verify the VerseMFD add-ons folder."
    try:
        _plain_directory(modules)
        if _present(modules / MARKET_NAV):
            return "Manage Wingman Navigation in the VerseMFD Marketplace. Keep only one copy."
    except FileNotFoundError:
        pass
    except OSError:
        return "Wingman Navigation could not verify the VerseMFD add-ons folder."
    destination = modules / "wingman-nav"
    try:
        _verified_bundle(destination, installed=True)
        return "Wingman Navigation is already staged. " + _REVIEW
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        previous = _previous_bridge(destination)
        if previous:
            return _upgrade_bridge(modules, content, previous) if update is True else _UPDATE
        return "An existing Wingman Navigation module differs. Review it before trying again."
    try:
        modules.mkdir(exist_ok=True)
        _stage_new_bridge(modules, content)
        _verified_bundle(destination)
    except (OSError, ValueError):
        return "Wingman Navigation staging could not be verified. Review existing add-ons before trying again."
    return "Wingman Navigation is staged. " + _REVIEW


def setup_status() -> str:
    """Report the next setup step without making changes."""
    if os.name != "nt":
        return _UNSUPPORTED
    versions = {key: app_version(key) for key in _PRODUCTS}
    missing = [product.name for app, product in _PRODUCTS.items() if not versions[app]]
    if missing:
        return "Install " + " and ".join(missing) + " from Microsoft Store."
    try:
        _navigation_module()
    except FileNotFoundError:
        if _needs_marketplace(versions["mfd"]):
            return _MARKETPLACE
        return "VerseGuide Desktop and VerseMFD are installed. Ask to install Wingman Navigation."
    except _DuplicateBridge:
        return _DUPLICATE
    except _OutdatedBridge:
        return _MARKETPLACE if _needs_marketplace(versions["mfd"]) else _UPDATE
    except (AttributeError, OSError, ValueError):
        return "Review the existing Wingman Navigation add-on before pairing."
    return READY_TO_PAIR
