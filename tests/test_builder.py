import os
import stat
import threading
import time
from pathlib import Path

import pytest

from packit.builder import BuildCancelled, BuildError, build_installer, format_bytes, resolve_tools
from packit.discovery import ToolSet
from packit.models import CompressionLevel, InstallerConfig


def write_script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "My Game"
    (folder / "data").mkdir(parents=True)
    (folder / "run.exe").write_bytes(b"MZ-game")
    (folder / "data" / "blob.bin").write_bytes(b"A" * 2000)
    return folder


@pytest.fixture
def fake_tools(tmp_path):
    arc = write_script(
        tmp_path / "fake-arc",
        """
printf 'FreeArc 0.666 creating archive\\n'
if [ "$1" = "a" ]; then
  for a in "$@"; do last="$a"; done
  archive="$5"
  printf 'Processed   0%%\\b\\b\\b 50%%\\n'
  printf 'Processed   0%%\\b\\b\\b 98%%\\n'
  printf 'fake-arc-data' > "$archive"
  printf 'Compressed 2 files, 2000 => 500 bytes\\n'
elif [ "$1" = "t" ]; then
  printf 'Testing archive: OK\\n'
fi
exit 0
""",
    )
    iscc = write_script(
        tmp_path / "fake-iscc",
        """
printf 'Compiler engine version: fake Inno Setup\\n'
mkdir -p output
printf 'fake-installer' > output/Setup.exe
printf 'Successful compile (0.1 sec).\\n'
exit 0
""",
    )
    unarc = tmp_path / "unarc.dll"
    unarc.write_bytes(b"fake-dll")
    return ToolSet(arc_exe=arc, unarc_dll=unarc, iscc=iscc)


def make_config(tmp_path: Path, game: Path, **overrides) -> InstallerConfig:
    values = dict(
        game_dir=str(game),
        game_exe="run.exe",
        game_name="Starlight Quest",
        version="2.3.4",
        publisher="Northwind Games",
        install_folder="Starlight Quest",
        installer_name="Starlight Quest-Setup",
        output_dir=str(tmp_path / "out"),
        compression=CompressionLevel.BALANCED,
    )
    values.update(overrides)
    return InstallerConfig(**values)


def snapshot(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_build_compress_compile_and_clean(tmp_path, game, fake_tools):
    work_root = tmp_path / "work"
    work_root.mkdir()
    before = snapshot(game)
    events = []
    config = make_config(tmp_path, game, music_volume=65)

    result = build_installer(config, on_event=events.append, tools=fake_tools, work_root=work_root)

    installer = tmp_path / "out" / "Starlight Quest-Setup.exe"
    assert result.installer_path == installer
    assert installer.read_bytes() == b"fake-installer"
    assert result.installer_bytes == len(b"fake-installer")
    assert result.archive_bytes == len(b"fake-arc-data")
    assert result.source_bytes == len(b"MZ-game") + 2000
    assert result.file_count == 2
    assert result.archive_percent == pytest.approx(result.archive_bytes / result.source_bytes * 100)
    assert snapshot(game) == before
    assert list(work_root.iterdir()) == []

    kinds = [event.kind for event in events]
    assert "done" in kinds
    assert kinds[-1] == "done"
    done = events[-1]
    assert done.result is result
    assert done.percent == 100.0
    stage_names = [event.stage for event in events if event.kind == "stage"]
    assert stage_names == ["check", "compress", "verify", "assets", "compile", "finalize", "done"]
    logs = "\n".join(event.message for event in events if event.kind == "log")
    assert "Removed temporary build files." in logs
    assert "Installer ready:" in logs
    assert "Successful compile" in logs
    percents = [event.percent for event in events if event.kind == "progress" and event.percent is not None]
    assert percents == sorted(percents)
    assert max(percents) <= 100.0


def test_no_verify_and_no_music_and_no_shortcuts(tmp_path, game, fake_tools):
    events = []
    config = make_config(
        tmp_path, game, verify_archive=False, music_file="", start_menu_shortcut=False,
        desktop_shortcut=False, launch_after_install=False,
    )
    result = build_installer(config, on_event=events.append, tools=fake_tools, work_root=tmp_path)
    assert result.installer_path.is_file()
    stage_names = [event.stage for event in events if event.kind == "stage"]
    assert "verify" not in stage_names
    logs = "\n".join(event.message for event in events if event.kind == "log")
    assert "Testing archive" not in logs


def test_build_writes_uninstall_manifest(tmp_path, game, fake_tools):
    (game / "data" / "empty").mkdir()
    (game / "café notes.txt").write_text("keep", encoding="utf-8")
    captured = tmp_path / "captured_manifest.txt"
    iscc = write_script(
        tmp_path / "capture-iscc",
        f"""
cp assets/packit_manifest.txt "{captured}"
mkdir -p output
printf 'fake-installer' > output/Setup.exe
printf 'Successful compile (0.1 sec).\\n'
exit 0
""",
    )
    tools = ToolSet(arc_exe=fake_tools.arc_exe, unarc_dll=fake_tools.unarc_dll, iscc=iscc)
    work_root = tmp_path / "work"
    work_root.mkdir()

    build_installer(make_config(tmp_path, game), tools=tools, work_root=work_root)

    raw = captured.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    lines = raw.decode("utf-8-sig").splitlines()
    assert "D|data" in lines
    assert "D|data\\empty" in lines
    assert "F|run.exe" in lines
    assert "F|data\\blob.bin" in lines
    assert "F|café notes.txt" in lines
    assert all(line.startswith(("D|", "F|")) for line in lines)
    assert list(work_root.iterdir()) == []


def test_insane_stages_srep_files_and_logs_warning(tmp_path, game, fake_tools):
    captured_ini = tmp_path / "captured_arc.ini"
    captured_srep = tmp_path / "captured_srep64.exe"
    iscc = write_script(
        tmp_path / "capture-iscc",
        f"""
cp assets/arc.ini "{captured_ini}"
cp assets/srep64.exe "{captured_srep}"
mkdir -p output
printf 'fake-installer' > output/Setup.exe
printf 'Successful compile (0.1 sec).\\n'
exit 0
""",
    )
    srep = tmp_path / "srep64.exe"
    srep.write_bytes(b"fake-srep64")
    tools = ToolSet(
        arc_exe=fake_tools.arc_exe, unarc_dll=fake_tools.unarc_dll, iscc=iscc, srep_exe=srep,
    )
    work_root = tmp_path / "work"
    work_root.mkdir()
    events = []
    config = make_config(tmp_path, game, compression=CompressionLevel.INSANE)

    result = build_installer(config, on_event=events.append, tools=tools, work_root=work_root)

    assert result.installer_path.is_file()
    assert captured_srep.read_bytes() == b"fake-srep64"
    ini = captured_ini.read_text(encoding="utf-8")
    assert "[External compressor:srep64]" in ini
    assert "packcmd = srep64 $$arcdatafile$$.tmp $$arcpackedfile$$.tmp" in ini
    assert "unpackcmd = srep64 -d $$arcpackedfile$$.tmp $$arcdatafile$$.tmp" in ini
    logs = "\n".join(event.message for event in events if event.kind == "log")
    assert "-msrep64+lzma:512m:max" in logs
    assert "Warning: Insane compression" in logs
    assert "6 to 8 GB of RAM" in logs
    assert "Staged srep64 and arc.ini" in logs
    assert list(work_root.iterdir()) == []


def test_insane_without_srep_fails_before_staging(tmp_path, game, fake_tools):
    work_root = tmp_path / "work"
    work_root.mkdir()
    config = make_config(tmp_path, game, compression=CompressionLevel.INSANE)
    with pytest.raises(BuildError) as info:
        build_installer(config, tools=fake_tools, work_root=work_root)
    assert "Insane compression needs srep64" in str(info.value)
    assert list(work_root.iterdir()) == []


def test_failed_compress_cleans_stage(tmp_path, game):
    work_root = tmp_path / "work"
    work_root.mkdir()
    arc = write_script(tmp_path / "bad-arc", "printf 'FreeArc error: disk full\\n'\nexit 3\n")
    iscc = write_script(tmp_path / "iscc", "exit 0\\n")
    unarc = tmp_path / "unarc.dll"
    unarc.write_bytes(b"x")
    tools = ToolSet(arc_exe=arc, unarc_dll=unarc, iscc=iscc)
    before = snapshot(game)

    with pytest.raises(BuildError) as info:
        build_installer(make_config(tmp_path, game), tools=tools, work_root=work_root)

    assert "FreeArc could not compress the game (exit code 3)" in str(info.value)
    assert "disk full" in str(info.value)
    assert not (tmp_path / "out").exists()
    assert list(work_root.iterdir()) == []
    assert snapshot(game) == before


def test_failed_verify_cleans_stage(tmp_path, game):
    arc = write_script(
        tmp_path / "verify-arc",
        """
if [ "$1" = "a" ]; then
  printf 'archive' > "$5"
  exit 0
fi
printf 'Testing archive: CRC error\\n'
exit 2
""",
    )
    iscc = write_script(tmp_path / "iscc", "exit 0\\n")
    unarc = tmp_path / "unarc.dll"
    unarc.write_bytes(b"x")
    work_root = tmp_path / "work"
    work_root.mkdir()
    tools = ToolSet(arc_exe=arc, unarc_dll=unarc, iscc=iscc)

    with pytest.raises(BuildError) as info:
        build_installer(make_config(tmp_path, game), tools=tools, work_root=work_root)
    assert "problem in the archive" in str(info.value)
    assert list(work_root.iterdir()) == []


def test_failed_compile_cleans_stage(tmp_path, game, fake_tools):
    iscc = write_script(tmp_path / "bad-iscc", "printf 'Error on line 4: bad syntax\\n'\nexit 1\n")
    tools = ToolSet(arc_exe=fake_tools.arc_exe, unarc_dll=fake_tools.unarc_dll, iscc=iscc)
    work_root = tmp_path / "work"
    work_root.mkdir()

    with pytest.raises(BuildError) as info:
        build_installer(make_config(tmp_path, game), tools=tools, work_root=work_root)
    assert "Inno Setup could not compile the installer (exit code 1)" in str(info.value)
    assert "bad syntax" in str(info.value)
    assert list(work_root.iterdir()) == []
    assert not (tmp_path / "out").exists()


def test_validation_failure_happens_before_staging(tmp_path, game, fake_tools):
    work_root = tmp_path / "work"
    work_root.mkdir()
    config = make_config(tmp_path, game, output_dir=str(game / "inside"))
    with pytest.raises(BuildError) as info:
        build_installer(config, tools=fake_tools, work_root=work_root)
    assert "outside the game folder" in str(info.value)
    assert list(work_root.iterdir()) == []


def test_game_folder_with_only_executable_is_valid(tmp_path, fake_tools):
    only_exe = tmp_path / "OnlyExe"
    only_exe.mkdir()
    (only_exe / "run.exe").write_bytes(b"MZ")
    result = build_installer(make_config(tmp_path, only_exe), tools=fake_tools, work_root=tmp_path)
    assert result.file_count == 1
    assert list(tmp_path.glob("packit-*")) == []


def test_cancel_before_start(tmp_path, game, fake_tools):
    work_root = tmp_path / "work"
    work_root.mkdir()
    event = threading.Event()
    event.set()
    with pytest.raises(BuildCancelled):
        build_installer(make_config(tmp_path, game), cancel_event=event, tools=fake_tools, work_root=work_root)
    assert list(work_root.iterdir()) == []
    assert not (tmp_path / "out").exists()


def test_cancel_during_compress_cleans_stage(tmp_path, game):
    arc = write_script(
        tmp_path / "slow-arc",
        "printf 'Processed 0%%\\n'\nexec sleep 10\n",
    )
    iscc = write_script(tmp_path / "iscc", "exit 0\\n")
    unarc = tmp_path / "unarc.dll"
    unarc.write_bytes(b"x")
    work_root = tmp_path / "work"
    work_root.mkdir()
    tools = ToolSet(arc_exe=arc, unarc_dll=unarc, iscc=iscc)
    cancel_event = threading.Event()

    def trigger():
        time.sleep(0.35)
        cancel_event.set()

    threading.Thread(target=trigger, daemon=True).start()
    started = time.monotonic()
    with pytest.raises(BuildCancelled):
        build_installer(make_config(tmp_path, game), cancel_event=cancel_event, tools=tools, work_root=work_root)
    assert time.monotonic() - started < 5
    assert list(work_root.iterdir()) == []
    assert not (tmp_path / "out").exists()


def test_format_bytes():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1023) == "1023 B"
    assert format_bytes(1024) == "1.0 KB"
    assert format_bytes(5 * 1024 * 1024) == "5.0 MB"


def test_resolve_tools_uses_env_and_falls_back(tmp_path, monkeypatch, fake_tools):
    monkeypatch.setenv("PACKIT_ARC", str(fake_tools.arc_exe))
    monkeypatch.setenv("PACKIT_ISCC", str(fake_tools.iscc))
    monkeypatch.delenv("PACKIT_INNO_SETUP", raising=False)
    from packit import discovery

    monkeypatch.setattr(discovery, "_windows_iscc_candidates", lambda: [])
    config = InstallerConfig(iscc_path="")
    tools = resolve_tools(config)
    assert tools.arc_exe == fake_tools.arc_exe
    assert tools.iscc == fake_tools.iscc
    assert tools.unarc_dll.is_file()

    # A stale selected path falls back to the discovered compiler.
    config.iscc_path = str(tmp_path / "missing" / "ISCC.exe")
    assert resolve_tools(config).iscc == fake_tools.iscc
