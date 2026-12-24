import json
import urllib.error

import pytest

from packit import updates
from packit.updates import UpdateCheckError, UpdateInfo, check_for_update, is_newer, parse_version


class FakeResponse:
    def __init__(self, payload):
        self._body = payload.encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_parse_and_compare_versions():
    assert parse_version("v1.0.2") == (1, 0, 2)
    assert parse_version("1.2") == (1, 2, 0)
    assert is_newer("1.0.2", "1.0.1") is True
    assert is_newer("v1.0.1", "1.0.1") is False
    assert is_newer("1.0.0", "1.0.1") is False
    with pytest.raises(ValueError):
        parse_version("nightly")


def test_check_for_update_finds_newer_release(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout=0):
        seen["url"] = request.full_url
        seen["user_agent"] = request.get_header("User-agent")
        seen["timeout"] = timeout
        return FakeResponse(json.dumps({
            "tag_name": "v1.0.2",
            "html_url": "https://github.com/BR3XALITYalt/PackIt/releases/tag/v1.0.2",
        }))

    monkeypatch.setattr(updates.urllib.request, "urlopen", fake_urlopen)
    info = check_for_update("1.0.1")

    assert isinstance(info, UpdateInfo)
    assert info.current_version == "1.0.1"
    assert info.latest_version == "1.0.2"
    assert info.update_available is True
    assert info.release_url.endswith("v1.0.2")
    assert seen["url"] == updates.GITHUB_LATEST_RELEASE_URL
    assert seen["user_agent"] == "PackIt/1.0.1"
    assert seen["timeout"] == 6.0


def test_check_for_update_same_version(monkeypatch):
    monkeypatch.setattr(
        updates.urllib.request, "urlopen",
        lambda request, timeout=0: FakeResponse(json.dumps({
            "tag_name": "v1.0.1",
            "html_url": "https://github.com/BR3XALITYalt/PackIt/releases/tag/v1.0.1",
        })),
    )
    info = check_for_update("1.0.1")
    assert info.update_available is False
    assert info.latest_version == "1.0.1"


def test_check_for_update_network_error(monkeypatch):
    def fail(request, timeout=0):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(updates.urllib.request, "urlopen", fail)
    with pytest.raises(UpdateCheckError, match="GitHub could not be reached"):
        check_for_update("1.0.1")


def test_check_for_update_bad_payload(monkeypatch):
    monkeypatch.setattr(
        updates.urllib.request, "urlopen",
        lambda request, timeout=0: FakeResponse(json.dumps({"message": "rate limited"})),
    )
    with pytest.raises(UpdateCheckError, match="release version"):
        check_for_update("1.0.1")
