import json
from zipfile import ZipFile

import pytest

import marketplace


@pytest.mark.parametrize("module_id", marketplace.MODULE_FILES)
def test_copy_preserves_source_except_license_and_author(module_id):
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
        assert manifest["id"] == module_id
        assert manifest["author"] == "reviewed-handle"
        assert manifest["license"] == "MIT"
        expected = {f"modules/{module_id}/{name}": data for name, data in
                    marketplace.module_files(module_id, "reviewed-handle", 2026).items()}
        assert set(archive.namelist()) == set(expected) | {"vmfd.json"}
        assert all(archive.read(name) == data for name, data in expected.items())
    with pytest.raises(FileExistsError):
        marketplace.export(module_id, "reviewed-handle", 2026, tmp_path / "a")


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
