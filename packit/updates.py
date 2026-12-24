"""Check GitHub for a newer PackIt release."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import __version__

GITHUB_LATEST_RELEASE_URL = "https://api.github.com/repos/BR3XALITYalt/PackIt/releases/latest"
RELEASES_PAGE_URL = "https://github.com/BR3XALITYalt/PackIt/releases"

_VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)$")


class UpdateCheckError(RuntimeError):
    """The update check failed and the user should be told why."""


@dataclass(frozen=True)
class UpdateInfo:
    current_version: str
    latest_version: str
    release_url: str
    update_available: bool


def parse_version(value: str) -> tuple[int, ...]:
    """Turn a version tag such as ``v1.0.2`` into a comparable tuple."""
    match = _VERSION_RE.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid version: {value!r}")
    parts = [int(part) for part in match.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    """Return True when ``latest`` is a newer release than ``current``."""
    return parse_version(latest) > parse_version(current)


def check_for_update(current_version: str = __version__, *, timeout: float = 6.0) -> UpdateInfo:
    """Ask GitHub for the latest published release."""
    request = urllib.request.Request(
        GITHUB_LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"PackIt/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateCheckError("GitHub could not be reached. Check your internet connection.") from exc
    except ValueError as exc:
        raise UpdateCheckError("GitHub returned an unexpected response.") from exc
    if not isinstance(data, dict):
        raise UpdateCheckError("GitHub returned an unexpected response.")
    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        raise UpdateCheckError("GitHub did not return a release version.")
    try:
        latest_version = tag.lstrip("vV")
        available = is_newer(latest_version, current_version)
    except ValueError as exc:
        raise UpdateCheckError("GitHub returned an unexpected version.") from exc
    release_url = str(data.get("html_url") or "").strip() or RELEASES_PAGE_URL
    return UpdateInfo(
        current_version=current_version,
        latest_version=latest_version,
        release_url=release_url,
        update_available=available,
    )
