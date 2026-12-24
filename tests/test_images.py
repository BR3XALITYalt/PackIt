import struct
import wave
from io import BytesIO
from pathlib import Path

import av
import pytest
from PIL import Image

from packit.audio import convert_to_mp3, mp3_bitrate_for_level
from packit.images import (
    SPEAKER_OFF_COLOR,
    SPEAKER_ON_COLOR,
    AssetError,
    check_image_file,
    load_preview,
    prepare_branding,
)
from packit.models import InstallerConfig


def test_builtin_branding_assets(tmp_path):
    config = InstallerConfig(game_name="Quest", brand_color="#3B82F6")
    assets = prepare_branding(config, tmp_path)
    stage = tmp_path / "assets"

    assert assets.accent_hex == "#3B82F6"
    assert assets.music_rel is None
    assert assets.speaker_on_rel is None
    assert assets.speaker_off_rel is None
    assert assets.license_rel is None
    assert (stage / "icon.ico").is_file()
    with Image.open(stage / "icon.ico") as icon:
        assert icon.format == "ICO"
        assert max(icon.ico.sizes()) == (256, 256)

    with Image.open(stage / "wizard.bmp") as wizard:
        assert wizard.format == "BMP"
        assert wizard.mode == "RGB"
        assert wizard.size == (404, 772)
    with Image.open(stage / "small.bmp") as small:
        assert small.format == "BMP"
        assert small.mode == "RGB"
        assert small.size == (256, 256)


def test_custom_images_are_fitted_and_24bit(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    wide = Image.new("RGB", (300, 100), (200, 30, 30))
    wide.save(source / "wide.png")
    tiny = Image.new("RGBA", (32, 48), (20, 120, 220, 255))
    tiny.save(source / "tiny.png")
    icon = Image.new("RGBA", (64, 64), (0, 200, 100, 255))
    icon.save(source / "icon.png")
    (source / "eula.txt").write_text("Terms")
    source_wav = source / "tone.wav"
    with wave.open(str(source_wav), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\x00\x00" * 2048)
    source_mp3 = source / "tune.mp3"
    convert_to_mp3(source_wav, source_mp3, level=0)

    config = InstallerConfig(
        game_name="Quest",
        wizard_image=str(source / "wide.png"),
        small_image=str(source / "tiny.png"),
        icon_file=str(source / "icon.png"),
        license_file=str(source / "eula.txt"),
        music_file=str(source_mp3),
    )
    assets = prepare_branding(config, tmp_path / "stage")
    stage = tmp_path / "stage" / "assets"

    with Image.open(stage / "wizard.bmp") as wizard:
        assert wizard.mode == "RGB"
        assert wizard.size == (404, 772)
    with Image.open(stage / "small.bmp") as small:
        assert small.mode == "RGB"
        assert small.size == (256, 256)
    assert assets.music_rel == r"assets\music.mp3"
    assert assets.music_ext == ".mp3"
    assert assets.speaker_on_rel == r"assets\speaker_on.bmp"
    assert assets.speaker_off_rel == r"assets\speaker_off.bmp"
    assert assets.license_rel == r"assets\license.txt"
    assert (stage / "music.mp3").read_bytes() != source_mp3.read_bytes()
    with av.open(str(stage / "music.mp3"), mode="r") as container:
        assert container.streams.audio[0].codec_context.bit_rate == mp3_bitrate_for_level(4) * 1000
    assert (stage / "license.txt").read_text() == "Terms"
    with Image.open(stage / "speaker_on.bmp") as speaker_on, Image.open(stage / "speaker_off.bmp") as speaker_off:
        assert speaker_on.format == "BMP" and speaker_on.mode == "RGB"
        assert speaker_off.format == "BMP" and speaker_off.mode == "RGB"
        assert speaker_on.size == (64, 64) and speaker_off.size == (64, 64)
        on_colors = {color for _count, color in speaker_on.getcolors(maxcolors=4096)}
        off_colors = {color for _count, color in speaker_off.getcolors(maxcolors=4096)}
        assert SPEAKER_ON_COLOR in on_colors
        assert SPEAKER_OFF_COLOR in off_colors


def test_ico_file_is_copied(tmp_path):
    ico = tmp_path / "custom.ico"
    Image.new("RGBA", (256, 256), (255, 0, 0, 255)).save(ico, format="ICO", sizes=[(16, 16), (256, 256)])
    config = InstallerConfig(icon_file=str(ico))
    assets = prepare_branding(config, tmp_path / "stage")
    assert assets.icon_rel == r"assets\icon.ico"
    assert (tmp_path / "stage" / "assets" / "icon.ico").read_bytes() == ico.read_bytes()


def test_preview_uses_brand_color():
    preview = load_preview(InstallerConfig(brand_color="#F43F5E"))
    assert preview.accent == (244, 63, 94)
    assert preview.wizard.size == (404, 772)
    assert preview.small.size == (256, 256)
    assert preview.icon.size == (256, 256)


def test_broken_image_raises_asset_error(tmp_path):
    broken = tmp_path / "broken.png"
    broken.write_text("not an image")
    with pytest.raises(AssetError):
        check_image_file(broken)
    with pytest.raises(AssetError):
        check_image_file(tmp_path / "missing.png")
    with pytest.raises(AssetError):
        prepare_branding(InstallerConfig(wizard_image=str(broken)), tmp_path / "stage")


def test_non_mp3_music_is_converted(tmp_path):
    wav = tmp_path / "tune.wav"
    with wave.open(str(wav), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\x00\x00" * 2048)

    assets = prepare_branding(InstallerConfig(music_file=str(wav)), tmp_path / "stage")
    mp3 = tmp_path / "stage" / "assets" / "music.mp3"
    assert assets.music_rel == r"assets\music.mp3"
    assert assets.music_ext == ".mp3"
    assert mp3.is_file()
    with av.open(str(mp3), mode="r") as container:
        stream = container.streams.audio[0]
        assert stream.codec_context.name.startswith("mp3")
        assert stream.codec_context.sample_rate == 44100
        assert stream.codec_context.layout.name == "stereo"
        assert stream.codec_context.bit_rate == mp3_bitrate_for_level(4) * 1000


def test_music_conversion_uses_selected_level(tmp_path):
    wav = tmp_path / "tune.wav"
    with wave.open(str(wav), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\x00\x00" * 2048)

    prepare_branding(InstallerConfig(music_file=str(wav), music_v_level=0), tmp_path / "stage")
    with av.open(str(tmp_path / "stage" / "assets" / "music.mp3"), mode="r") as container:
        stream = container.streams.audio[0]
        assert stream.codec_context.bit_rate == mp3_bitrate_for_level(0) * 1000


def test_added_mp3_is_reencoded_at_selected_level(tmp_path):
    wav = tmp_path / "tune.wav"
    with wave.open(str(wav), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\x00\x00" * 2048)
    source_mp3 = tmp_path / "source.mp3"
    convert_to_mp3(wav, source_mp3, level=0)

    prepare_branding(
        InstallerConfig(music_file=str(source_mp3), music_v_level=9), tmp_path / "stage"
    )
    target = tmp_path / "stage" / "assets" / "music.mp3"
    assert target.read_bytes() != source_mp3.read_bytes()
    with av.open(str(target), mode="r") as container:
        stream = container.streams.audio[0]
        assert stream.codec_context.bit_rate == mp3_bitrate_for_level(9) * 1000


def test_invalid_music_is_rejected(tmp_path):
    bad = tmp_path / "tune.ogg"
    bad.write_bytes(b"not audio")
    with pytest.raises(AssetError, match="Could not convert the music file to MP3"):
        prepare_branding(InstallerConfig(music_file=str(bad)), tmp_path / "stage")
    assert not (tmp_path / "stage" / "assets" / "music.mp3").exists()


def test_invalid_color_falls_back_to_default_preview():
    preview = load_preview(InstallerConfig(brand_color="not-a-color"))
    assert preview.accent == (20, 184, 166)


def _png_bytes(size: int, color: tuple[int, int, int, int]) -> bytes:
    buffer = BytesIO()
    Image.new("RGBA", (size, size), color).save(buffer, format="PNG")
    return buffer.getvalue()


def make_exe_with_icons(path: Path, icons: list[tuple[int, int, bytes]]) -> Path:
    """Build a small PE32 file whose resources hold one icon group.

    icons: list of (size, bit_count, image_bytes).
    """
    count = len(icons)
    icon_type_offset = 0x60
    icon_langs_offset = icon_type_offset + 16 + 8 * count
    icon_data_entries = icon_langs_offset + 24 * count
    group_data_offset = icon_data_entries + 16 * count
    group_length = 6 + 14 * count
    icon_data_offset = group_data_offset + group_length

    directories = bytearray(group_data_offset)
    # Root directory: RT_GROUP_ICON (14) and RT_ICON (3).
    struct.pack_into("<HH", directories, 12, 0, 2)
    struct.pack_into("<IIII", directories, 16, 14, 0x80000020, 3, 0x80000000 | icon_type_offset)
    # RT_GROUP_ICON -> id 1 -> language 1033 -> data entry.
    struct.pack_into("<HH", directories, 0x20 + 12, 0, 1)
    struct.pack_into("<II", directories, 0x20 + 16, 1, 0x80000038)
    struct.pack_into("<HH", directories, 0x38 + 12, 0, 1)
    struct.pack_into("<II", directories, 0x38 + 16, 1033, 0x50)
    struct.pack_into("<IIII", directories, 0x50, 0x1000 + group_data_offset, group_length, 0, 0)
    # RT_ICON -> each icon id -> its language directory -> data entry.
    struct.pack_into("<HH", directories, icon_type_offset + 12, 0, count)
    icon_entries = bytearray()
    group = bytearray(struct.pack("<HHH", 0, 1, count))
    for index, (size, bit_count, blob) in enumerate(icons):
        icon_id = index + 1
        language_dir = icon_langs_offset + 24 * index
        data_entry = icon_data_entries + index * 16
        struct.pack_into(
            "<II", directories, icon_type_offset + 16 + index * 8,
            icon_id, 0x80000000 | language_dir,
        )
        struct.pack_into("<HH", directories, language_dir + 12, 0, 1)
        struct.pack_into("<II", directories, language_dir + 16, 1033, data_entry)
        struct.pack_into("<IIII", directories, data_entry, 0x1000 + icon_data_offset, len(blob), 0, 0)
        icon_data_offset += len(blob)
        group += struct.pack(
            "<BBBBHHIH", size if size < 256 else 0, size if size < 256 else 0, 0, 0, 1,
            bit_count, len(blob), icon_id,
        )
        icon_entries += blob
    resources = bytes(directories) + bytes(group) + bytes(icon_entries)

    dos = bytearray(0x80)
    dos[0:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 0x80)
    coff = struct.pack("<HHIIIHH", 0x14C, 1, 0, 0, 0, 0xE0, 0x102)
    optional = bytearray(0xE0)
    struct.pack_into("<H", optional, 0, 0x10B)
    struct.pack_into("<I", optional, 92, 16)
    struct.pack_into("<II", optional, 96 + 2 * 8, 0x1000, len(resources))
    section = b".rsrc\0\0\0" + struct.pack(
        "<IIIIIIHHI", len(resources), 0x1000, len(resources), 0x200, 0, 0, 0, 0, 0x40000040
    )
    header = bytes(dos) + b"PE\0\0" + coff + bytes(optional) + section
    path.write_bytes(header + b"\0" * (0x200 - len(header)) + resources)
    return path


def test_exe_icon_uses_highest_quality_for_icon_and_logo(tmp_path):
    red = _png_bytes(48, (220, 20, 20, 255))
    blue = _png_bytes(48, (20, 20, 220, 255))
    green = _png_bytes(256, (20, 200, 30, 255))
    exe = make_exe_with_icons(
        tmp_path / "game.exe",
        [(48, 8, red), (48, 32, blue), (256, 32, green)],
    )
    config = InstallerConfig(icon_file=str(exe), small_image=str(exe))
    assert config.validate_branding() == []

    preview = load_preview(config)
    assert preview.icon.size == (256, 256)
    assert preview.icon.getpixel((10, 10))[:3] == (20, 200, 30)
    assert preview.small.size == (256, 256)
    assert preview.small.getpixel((10, 10))[:3] == (20, 200, 30)

    assets = prepare_branding(config, tmp_path / "stage")
    stage = tmp_path / "stage" / "assets"
    assert assets.icon_rel == r"assets\icon.ico"
    with Image.open(stage / "icon.ico") as icon:
        assert max(icon.ico.sizes()) == (256, 256)
        icon.size = (256, 256)
        assert icon.convert("RGBA").getpixel((10, 10))[:3] == (20, 200, 30)
    with Image.open(stage / "small.bmp") as small:
        assert small.size == (256, 256)
        assert small.getpixel((10, 10)) == (20, 200, 30)
    check_image_file(exe)


def test_exe_without_icon_is_rejected(tmp_path):
    no_icon = make_exe_with_icons(tmp_path / "plain.exe", [])
    with pytest.raises(AssetError, match="Could not read an icon"):
        prepare_branding(InstallerConfig(icon_file=str(no_icon)), tmp_path / "stage")
    not_pe = tmp_path / "fake.exe"
    not_pe.write_bytes(b"MZ")
    with pytest.raises(AssetError, match="Could not read an icon"):
        check_image_file(not_pe)
