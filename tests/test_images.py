import wave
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
