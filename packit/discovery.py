"""Find the bundled FreeArc files and Inno Setup compiler."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ToolSet:
    arc_exe: Path
    unarc_dll: Path
    iscc: Path | None = None
    srep_exe: Path | None = None
    arc_version: str = "0.666"


def app_root() -> Path:
    """Return the folder that holds vendor/ (also works in a frozen app)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def bundled_dir() -> Path:
    return app_root() / "vendor" / "freearc"


def bundled_inno_dir() -> Path:
    return app_root() / "vendor" / "inno"


def find_bundled_iscc() -> Path | None:
    """Return the bundled Inno Setup compiler, if present."""
    folder = bundled_inno_dir()
    for name in ("ISCC.exe", "iscc.exe"):
        path = folder / name
        if path.is_file():
            return path
    return None


def find_arc() -> Path | None:
    """Return the bundled FreeArc console program, if present."""
    override = os.environ.get("PACKIT_ARC", "").strip()
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    folder = bundled_dir()
    candidates.extend([folder / "Arc.exe", folder / "arc.exe"])
    for path in candidates:
        if path.is_file():
            return path
    return None


def find_unarc() -> Path | None:
    path = bundled_dir() / "unarc.dll"
    return path if path.is_file() else None


def find_srep() -> Path | None:
    """Return the bundled srep64 preprocessor, if present."""
    override = os.environ.get("PACKIT_SREP", "").strip()
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    folder = bundled_dir()
    candidates.extend([folder / "srep64.exe", folder / "srep64"])
    for path in candidates:
        if path.is_file():
            return path
    return None


def find_bundled_tools() -> ToolSet | None:
    arc = find_arc()
    unarc = find_unarc()
    if arc is None or unarc is None:
        return None
    return ToolSet(arc_exe=arc, unarc_dll=unarc)


def _bundled_iscc_candidates() -> list[Path]:
    if os.name != "nt":
        return []
    path = find_bundled_iscc()
    return [path] if path is not None else []


def _windows_iscc_candidates() -> list[Path]:
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_name, "")
        if base:
            for version in ("7", "6"):
                candidates.append(Path(base) / f"Inno Setup {version}" / "ISCC.exe")
    if local_app_data:
        for version in ("7", "6"):
            candidates.append(Path(local_app_data) / "Programs" / f"Inno Setup {version}" / "ISCC.exe")

    if os.name == "nt":
        try:
            import winreg
        except ImportError:
            winreg = None  # type: ignore[assignment]
        if winreg is not None:
            views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
            for hive, prefix in (
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
            ):
                for version in ("7", "6"):
                    for view in views:
                        try:
                            with winreg.OpenKey(hive, f"{prefix}\\Inno Setup {version}_is1", 0, winreg.KEY_READ | view) as key:
                                location, _ = winreg.QueryValueEx(key, "InstallLocation")
                        except OSError:
                            continue
                        if location:
                            candidates.append(Path(location) / "ISCC.exe")
    return candidates


def iscc_candidates(preferred: str = "") -> list[Path]:
    """List Inno Setup compiler paths in the order PackIt should try them.

    A selected newer copy and environment overrides come first. The bundled
    compiler comes next, then installed copies and PATH.
    """
    candidates: list[Path] = []
    if preferred.strip():
        candidates.append(Path(preferred.strip()).expanduser())
    for env_name in ("PACKIT_ISCC", "PACKIT_INNO_SETUP"):
        value = os.environ.get(env_name, "").strip()
        if value:
            path = Path(value).expanduser()
            candidates.append(path / "ISCC.exe" if path.is_dir() else path)
    candidates.extend(_bundled_iscc_candidates())
    candidates.extend(_windows_iscc_candidates())
    for name in ("ISCC.exe", "iscc"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    return candidates


def find_iscc(preferred: str = "") -> Path | None:
    """Return the first existing ISCC.exe. Inno Setup 6 or newer is required."""
    seen: set[str] = set()
    for path in iscc_candidates(preferred):
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            return path
    return None
