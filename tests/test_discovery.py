from pathlib import Path

import pytest

from packit import discovery


REQUIRED_INNO_FILES = [
    "ISCC.exe",
    "ISCmplr.dll",
    "ISCmplr.dll.issig",
    "ISPP.dll",
    "ISPP.dll.issig",
    "ISPPBuiltins.iss",
    "Default.isl",
    "Setup.e32",
    "Setup.e32.issig",
    "SetupCustomStyle.e32",
    "SetupCustomStyle.e32.issig",
    "SetupLdr.e32",
    "SetupLdr.e32.issig",
    "is7z.dll",
    "is7z.dll.issig",
    "islzma.dll",
    "islzma.dll.issig",
    "license.txt",
]


def test_bundled_inno_files_are_present():
    folder = discovery.bundled_inno_dir()
    for name in REQUIRED_INNO_FILES:
        assert (folder / name).is_file(), name
    assert discovery.find_bundled_iscc() == folder / "ISCC.exe"
    license_text = (folder / "license.txt").read_text(encoding="utf-8", errors="replace")
    assert "Jordan Russell" in license_text


def test_selected_copy_and_env_come_before_bundled_inno(tmp_path, monkeypatch):
    preferred = tmp_path / "newer" / "ISCC.exe"
    env_copy = tmp_path / "env" / "ISCC.exe"
    bundled = tmp_path / "bundled" / "ISCC.exe"
    for path in (preferred, env_copy, bundled):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"MZ")

    monkeypatch.setattr(discovery, "_bundled_iscc_candidates", lambda: [bundled])
    monkeypatch.setattr(discovery, "_windows_iscc_candidates", lambda: [])
    monkeypatch.setattr(discovery.shutil, "which", lambda name: None)
    monkeypatch.setenv("PACKIT_ISCC", str(env_copy))
    monkeypatch.delenv("PACKIT_INNO_SETUP", raising=False)

    assert discovery.find_iscc(str(preferred)) == preferred
    assert discovery.find_iscc("") == env_copy

    monkeypatch.delenv("PACKIT_ISCC", raising=False)
    assert discovery.find_iscc("") == bundled
    assert discovery.find_iscc(str(tmp_path / "missing" / "ISCC.exe")) == bundled


def test_bundled_inno_is_windows_only(monkeypatch):
    bundled = Path("ISCC.exe")
    monkeypatch.setattr(discovery, "find_bundled_iscc", lambda: bundled)
    monkeypatch.setattr(discovery, "os", type("FakeOS", (), {"name": "nt"})())
    assert discovery._bundled_iscc_candidates() == [bundled]
    monkeypatch.setattr(discovery, "os", type("FakeOS", (), {"name": "posix"})())
    assert discovery._bundled_iscc_candidates() == []
