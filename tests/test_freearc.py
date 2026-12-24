from pathlib import Path

from packit.freearc import SREP_ARC_INI, build_add_args, build_test_args, clean_log_line, parse_percent
from packit.models import CompressionLevel


def test_build_add_args_is_solid_and_relative():
    args = build_add_args("/tools/Arc.exe", "/tmp/stage/payload.arc", CompressionLevel.MAXIMUM)
    assert args == ["/tools/Arc.exe", "a", "-m7", "-s", "-r", "/tmp/stage/payload.arc", "*"]


def test_build_add_args_insane_uses_srep_and_lzma():
    args = build_add_args("Arc.exe", "payload.arc", CompressionLevel.INSANE)
    assert args == ["Arc.exe", "a", "-msrep64+lzma:512m:max", "-s", "-r", "payload.arc", "*"]


def test_srep_config_has_only_supported_keys():
    supported = {"packcmd", "unpackcmd", "mem", "cmem", "dmem", "default", "packedfile", "datafile", "solid", "options"}

    def keys(text: str) -> set[str]:
        found = set()
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith(";") or line.startswith("[") or "=" not in line:
                continue
            found.add(line.split("=", 1)[0].strip().lower())
        return found

    assert keys(SREP_ARC_INI) <= supported
    arc_ini = Path(__file__).resolve().parent.parent / "vendor" / "freearc" / "arc.ini"
    text = arc_ini.read_text(encoding="ascii")
    section = text.split("[External compressor:srep64]", 1)[1]
    section = section.split("\n[", 1)[0]
    assert keys(section) <= supported
    assert "header" not in keys(section)


def test_build_test_args():
    assert build_test_args("Arc.exe", "payload.arc") == ["Arc.exe", "t", "--", "payload.arc"]


def test_parse_percent():
    assert parse_percent("Processed   0%") == 0
    assert parse_percent("Processed   0%\b\b\b\b 98%") == 98
    assert parse_percent("Compressed 5 files, 620,037 => 398,605 bytes. Ratio 64.2%") == 2
    assert parse_percent("no progress here") is None
    assert parse_percent("150%") is None


def test_clean_log_line():
    assert clean_log_line("Processed   0%\b\b\b\b 98%") == "Processed 0% 98%"
    assert clean_log_line("\x1b[31mError\x1b[0m") == "[31mError[0m"
    assert clean_log_line("  hello\tworld  ") == "hello\tworld"
