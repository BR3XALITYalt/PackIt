"""FreeArc command lines and console-output helpers."""

from __future__ import annotations

import re
from pathlib import Path

from .models import CompressionLevel

_PERCENT_RE = re.compile(r"(\d{1,3})%")

# Minimal FreeArc config for the installer's unarc.dll when the archive uses srep.
SREP_ARC_INI = (
    "[External compressor:srep64]\r\n"
    "header = 0\r\n"
    "packcmd = srep64 $$arcdatafile$$.tmp $$arcpackedfile$$.tmp\r\n"
    "unpackcmd = srep64 -d $$arcpackedfile$$.tmp $$arcdatafile$$.tmp\r\n"
)


def build_add_args(arc_exe: str | Path, archive_path: str | Path, level: CompressionLevel) -> list[str]:
    """Build the FreeArc command that creates one solid archive.

    The command runs with the game folder as its working directory, so the
    wildcard stores files relative to that folder (no parent path in the arc).
    """
    return [
        str(arc_exe),
        "a",
        level.flag,
        "-s",
        "-r",
        str(archive_path),
        "*",
    ]


def build_test_args(arc_exe: str | Path, archive_path: str | Path) -> list[str]:
    """Build the FreeArc command that verifies an archive."""
    return [str(arc_exe), "t", "--", str(archive_path)]


def parse_percent(text: str) -> int | None:
    """Return the last percentage shown in one console output line."""
    matches = _PERCENT_RE.findall(text)
    if not matches:
        return None
    value = int(matches[-1])
    if value < 0 or value > 100:
        return None
    return value


def clean_log_line(line: str) -> str:
    """Make FreeArc console progress readable as a normal log line."""
    text = line.replace("\b", " ")
    text = "".join(ch for ch in text if ch == "\t" or ord(ch) >= 32)
    text = re.sub(r"[ ]{2,}", " ", text).strip()
    return text
