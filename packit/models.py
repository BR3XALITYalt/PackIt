"""Project settings and validation for PackIt."""

from __future__ import annotations

import ntpath
import re
from dataclasses import dataclass, fields
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from .audio import DEFAULT_MP3_LEVEL, MP3_LEVEL_COUNT

DEFAULT_ACCENT = "#14B8A6"
PRESET_COLORS = {
    "Teal": "#14B8A6",
    "Ocean": "#3B82F6",
    "Violet": "#8B5CF6",
    "Rose": "#F43F5E",
    "Amber": "#F59E0B",
    "Slate": "#64748B",
}

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"}
ICON_EXTENSIONS = IMAGE_EXTENSIONS | {".ico"}
ICON_SOURCE_EXTENSIONS = ICON_EXTENSIONS | {".exe"}
LOGO_SOURCE_EXTENSIONS = IMAGE_EXTENSIONS | {".exe"}
LICENSE_EXTENSIONS = {".txt", ".rtf"}

_WINDOWS_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class CompressionLevel(str, Enum):
    FAST = "fast"
    BALANCED = "balanced"
    MAXIMUM = "maximum"
    INSANE = "insane"

    @property
    def title(self) -> str:
        return {
            "fast": "Fast",
            "balanced": "Balanced",
            "maximum": "Maximum",
            "insane": "Insane",
        }[self.value]

    @property
    def description(self) -> str:
        return {
            "fast": "Quickest build. Good when you want to ship now.",
            "balanced": "Best mix of size and speed for most games.",
            "maximum": "Smallest archive. Uses more time and memory.",
            "insane": "Smallest archive. Uses srep plus tuned LZMA. Needs lots of RAM, disk space and time.",
        }[self.value]

    @property
    def flag(self) -> str:
        return {
            "fast": "-m3",
            "balanced": "-m5",
            "maximum": "-m7",
            "insane": "-msrep64+lzma:512m:max",
        }[self.value]

    @property
    def badge(self) -> str:
        if self is CompressionLevel.INSANE:
            return "srep + LZMA, 512 MB, solid"
        return f"{self.flag}, solid"

    @property
    def uses_srep(self) -> bool:
        return self is CompressionLevel.INSANE


def sanitize_file_name(value: str, fallback: str = "Game") -> str:
    """Turn a title into a safe Windows file or folder name."""
    name = _WINDOWS_BAD_CHARS.sub("-", (value or "").strip())
    name = re.sub(r"-{2,}", "-", name)
    name = name.strip(" .-")
    if not name:
        return fallback
    if name.split(".")[0].upper() in _WINDOWS_RESERVED:
        name = f"{name}-App"
    return name.rstrip(" .")[:100] or fallback


def normalize_game_exe(value: str) -> str:
    """Return a relative Windows-style path for the game executable."""
    exe = (value or "").strip().strip('"').replace("/", "\\")
    while exe.startswith(".\\"):
        exe = exe[2:]
    return exe


def _has_control_chars(value: str) -> bool:
    return bool(_CONTROL_CHARS.search(value))


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child_r = child.resolve(strict=False)
        parent_r = parent.resolve(strict=False)
    except OSError:
        return False
    return child_r == parent_r or parent_r in child_r.parents


def _version_info_version(version: str) -> str:
    match = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?", version or "")
    if not match:
        return "1.0.0.0"
    parts = [min(int(part or 0), 65535) for part in match.groups()]
    return ".".join(str(part) for part in parts)


@dataclass
class InstallerConfig:
    """All settings for one installer project."""

    game_dir: str = ""
    game_exe: str = ""
    game_name: str = ""
    version: str = "1.0.0"
    publisher: str = ""
    install_folder: str = ""
    installer_name: str = ""
    output_dir: str = ""

    compression: CompressionLevel = CompressionLevel.BALANCED
    verify_archive: bool = True

    brand_color: str = DEFAULT_ACCENT
    icon_file: str = ""
    wizard_image: str = ""
    small_image: str = ""
    welcome_title: str = ""
    welcome_text: str = ""
    license_file: str = ""

    music_file: str = ""
    music_v_level: int = DEFAULT_MP3_LEVEL
    music_loop: bool = True
    music_autostart: bool = True
    music_volume: int = 40

    start_menu_shortcut: bool = True
    desktop_shortcut: bool = False
    launch_after_install: bool = True

    iscc_path: str = ""

    # ----- derived names -----

    @property
    def display_name(self) -> str:
        return self.game_name.strip() or "Untitled Game"

    @property
    def effective_publisher(self) -> str:
        return self.publisher.strip() or self.display_name

    @property
    def link_label(self) -> str:
        """A game title that is safe inside quoted Inno Setup parameters."""
        text = self.display_name
        for old, new in (('"', "'"), ("\\", "-"), ("/", "-"), ("{", "("), ("}", ")")):
            text = text.replace(old, new)
        return text.strip() or "Game"

    @property
    def normalized_game_exe(self) -> str:
        return normalize_game_exe(self.game_exe)

    @property
    def install_folder_name(self) -> str:
        source = self.install_folder.strip() or self.game_name.strip()
        return sanitize_file_name(source, "Game")

    @property
    def installer_slug(self) -> str:
        raw = self.installer_name.strip()
        if raw.lower().endswith(".exe"):
            raw = raw[:-4]
        if not raw:
            raw = f"{self.install_folder_name}-Setup"
        return sanitize_file_name(raw, "Game-Setup")

    @property
    def installer_filename(self) -> str:
        return f"{self.installer_slug}.exe"

    @property
    def app_id(self) -> str:
        return str(uuid5(NAMESPACE_URL, f"packit-installer:{self.installer_slug.casefold()}")).upper()

    @property
    def version_info_version(self) -> str:
        return _version_info_version(self.version)

    @property
    def music_ext(self) -> str:
        return Path(self.music_file).suffix.lower() if self.music_file else ""

    # ----- validation -----

    def validate_game(self) -> list[str]:
        errors: list[str] = []
        for label, value in (
            ("Game title", self.game_name),
            ("Version", self.version),
            ("Publisher", self.publisher),
            ("Install folder name", self.install_folder),
            ("Installer file name", self.installer_name),
        ):
            if _has_control_chars(value):
                errors.append(f"{label} contains a line break or control character.")

        if not self.game_name.strip():
            errors.append("Enter a game title.")
        if not self.version.strip():
            errors.append("Enter a version, for example 1.0.0.")

        if not self.game_dir.strip():
            errors.append("Choose the game folder.")
        else:
            game_dir = Path(self.game_dir).expanduser()
            if not game_dir.is_dir():
                errors.append("The game folder does not exist.")

        exe = self.normalized_game_exe
        if not exe:
            errors.append("Choose the game executable (for example game.exe).")
        else:
            drive, _ = ntpath.splitdrive(exe)
            if drive or exe.startswith("\\\\") or ntpath.isabs(exe) or ".." in exe.split("\\"):
                errors.append("The game executable must be a relative path inside the game folder.")
            elif not exe.lower().endswith(".exe"):
                errors.append("The game executable must be an .exe file.")
            elif self.game_dir.strip() and not (Path(self.game_dir).expanduser() / Path(exe)).is_file():
                errors.append(f"The game executable was not found: {exe}")

        if not self.output_dir.strip():
            errors.append("Choose an output folder.")
        else:
            output = Path(self.output_dir).expanduser()
            if output.exists() and not output.is_dir():
                errors.append("The output path is a file. Choose a folder.")
            if self.game_dir.strip() and Path(self.game_dir).expanduser().is_dir():
                if _is_within(output, Path(self.game_dir).expanduser()):
                    errors.append("Choose an output folder outside the game folder. This keeps the game folder clean.")
        return errors

    def validate_branding(self) -> list[str]:
        errors: list[str] = []
        if not HEX_COLOR_RE.match(self.brand_color or ""):
            errors.append("Brand color must be a hex color like #14B8A6.")

        for label, value, allowed in (
            ("Icon", self.icon_file, ICON_SOURCE_EXTENSIONS),
            ("Wizard image", self.wizard_image, IMAGE_EXTENSIONS),
            ("Small image", self.small_image, LOGO_SOURCE_EXTENSIONS),
        ):
            if not value:
                continue
            path = Path(value).expanduser()
            if not path.is_file():
                errors.append(f"{label} file was not found: {value}")
            elif path.suffix.lower() not in allowed:
                errors.append(f"{label} uses an unsupported file type. Use {', '.join(sorted(allowed))}.")

        if self.license_file:
            path = Path(self.license_file).expanduser()
            if not path.is_file():
                errors.append(f"License file was not found: {self.license_file}")
            elif path.suffix.lower() not in LICENSE_EXTENSIONS:
                errors.append("License file must be a .txt or .rtf file.")

        if self.music_file:
            path = Path(self.music_file).expanduser()
            if not path.is_file():
                errors.append(f"Music file was not found: {self.music_file}")

        try:
            level = int(self.music_v_level)
        except (TypeError, ValueError):
            level = -1
        if not 0 <= level < MP3_LEVEL_COUNT:
            errors.append(f"MP3 V level must be from 0 to {MP3_LEVEL_COUNT - 1}.")
        return errors

    def validate(self) -> list[str]:
        return self.validate_game() + self.validate_branding()

    # ----- save / load -----

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            data[item.name] = value.value if isinstance(value, CompressionLevel) else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InstallerConfig":
        known = {item.name for item in fields(cls)}
        clean = {key: value for key, value in (data or {}).items() if key in known}

        try:
            clean["compression"] = CompressionLevel(str(clean.get("compression", "balanced")).lower())
        except ValueError:
            clean["compression"] = CompressionLevel.BALANCED

        for key in ("verify_archive", "music_loop", "music_autostart",
                    "start_menu_shortcut", "desktop_shortcut", "launch_after_install"):
            if key in clean:
                clean[key] = bool(clean[key])

        try:
            clean["music_volume"] = max(0, min(100, int(clean.get("music_volume", 40))))
        except (TypeError, ValueError):
            clean["music_volume"] = 40

        try:
            clean["music_v_level"] = max(
                0, min(MP3_LEVEL_COUNT - 1, int(clean.get("music_v_level", DEFAULT_MP3_LEVEL)))
            )
        except (TypeError, ValueError):
            clean["music_v_level"] = DEFAULT_MP3_LEVEL

        for key, value in list(clean.items()):
            if value is None:
                clean[key] = ""
        return cls(**clean)
